use std::collections::{HashSet, HashMap};

pub const CONTRACT_VERSION: u32 = 2;
pub const MAX_MESSAGE_BYTES: usize = 65_536;

#[derive(Clone, Debug)]
pub struct BoxDiagnostics {
    pub box_id: String,
    pub network_id: String,
    pub status: String,
    pub health: f32,
    pub version: String,
    pub cpu_percent: f32,
    pub ram_bytes: u64,
    pub tasks_started: u64,
    pub tasks_succeeded: u64,
    pub tasks_failed: u64,
    pub cancellations: u64,
    pub context_count: usize,
}

pub struct DeepBoxEngine {
    box_id: String,
    network_id: String,
    status: String,
    health: f32,
    capabilities: HashSet<String>,
    contexts: HashMap<String, (String, u64)>,
    experiences: Vec<(String, String, u64)>,
    tasks_started: u64,
    tasks_succeeded: u64,
    tasks_failed: u64,
    cancellations: u64,
}

impl DeepBoxEngine {
    pub fn new(box_id: &str, network_id: &str) -> Result<Self, &'static str> {
        if box_id.len() != 5 || !box_id.starts_with("box") {
            return Err("invalid box_id");
        }
        let mut capabilities = HashSet::new();
        for item in ["json_messages", "shared_memory", "task_execution"] {
            capabilities.insert(item.to_string());
        }
        Ok(Self {
            box_id: box_id.to_string(),
            network_id: network_id.to_string(),
            status: "ready".to_string(),
            health: 1.0,
            capabilities,
            contexts: HashMap::new(),
            experiences: Vec::new(),
            tasks_started: 0,
            tasks_succeeded: 0,
            tasks_failed: 0,
            cancellations: 0,
        })
    }

    pub fn register_capability(&mut self, capability: &str) -> Result<(), &'static str> {
        if capability.is_empty() || capability.len() > 128 {
            return Err("invalid capability");
        }
        self.capabilities.insert(capability.to_string());
        Ok(())
    }

    pub fn offers(&self, capability: &str) -> bool {
        self.capabilities.contains(capability)
    }

    pub fn negotiate(&self, required: &[String]) -> Result<f32, Vec<String>> {
        let missing: Vec<String> = required
            .iter()
            .filter(|item| !self.offers(item))
            .cloned()
            .collect();
        if !missing.is_empty() || self.status != "ready" && self.status != "degraded" {
            Err(missing)
        } else {
            Ok(self.health)
        }
    }

    pub fn set_context(&mut self, context_id: &str, source: &str, data: &str) -> Result<(), &'static str> {
        if context_id.is_empty() || data.len() > MAX_MESSAGE_BYTES || self.contexts.len() >= 32 {
            return Err("context rejected");
        }
        if self.contexts.contains_key(context_id) {
            return Err("context exists");
        }
        let fingerprint = fnv1a(data.as_bytes());
        self.contexts.insert(context_id.to_string(), (source.to_string(), fingerprint));
        Ok(())
    }

    pub fn record_experience(&mut self, category: &str, record: &str, evidence: &[&str]) -> Result<u64, &'static str> {
        if !matches!(category, "experience" | "error" | "goal" | "collaboration") {
            return Err("unsupported category");
        }
        if self.experiences.len() >= 1024 {
            return Err("retention limit reached");
        }
        if evidence.iter().any(|id| !self.contexts.contains_key(*id)) {
            return Err("unknown evidence context");
        }
        let fingerprint = fnv1a(record.as_bytes());
        self.experiences.push((category.to_string(), record.to_string(), fingerprint));
        Ok(self.experiences.len() as u64)
    }

    pub fn execute(
        &mut self,
        correlation_id: &str,
        capability: &str,
        context_json: &str,
        approved_sensitive: bool,
        cancelled: bool,
    ) -> Result<String, String> {
        self.tasks_started += 1;
        if cancelled {
            self.tasks_failed += 1;
            self.cancellations += 1;
            return Err(format!(
                r#"{{"status":"failed","error":{{"type":"Cancelled"}},"correlation_id":"{}","schema_version":2}}"#,
                correlation_id
            ));
        }
        if context_json.contains("\"sensitive\":true") && !approved_sensitive {
            self.tasks_failed += 1;
            return Err(format!(
                r#"{{"status":"failed","error":{{"type":"PermissionDenied"}},"correlation_id":"{}","schema_version":2}}"#,
                correlation_id
            ));
        }
        if !self.offers(capability) {
            self.tasks_failed += 1;
            return Err(format!(
                r#"{{"status":"failed","error":{{"type":"CapabilityUnavailable"}},"correlation_id":"{}","schema_version":2}}"#,
                correlation_id
            ));
        }
        self.tasks_succeeded += 1;
        Ok(format!(
            r#"{{"status":"succeeded","box_id":"{}","network_id":"{}","correlation_id":"{}","schema_version":2,"uncertainty":0.1,"help_required":false}}"#,
            self.box_id, self.network_id, correlation_id
        ))
    }

    pub fn cancel(&mut self) {
        self.status = "degraded".to_string();
        self.health = 0.5;
        self.cancellations += 1;
    }

    pub fn shutdown(&mut self) {
        self.status = "offline".to_string();
        self.health = 0.0;
    }

    pub fn diagnostics(&self) -> BoxDiagnostics {
        BoxDiagnostics {
            box_id: self.box_id.clone(),
            network_id: self.network_id.clone(),
            status: self.status.clone(),
            health: self.health,
            version: "4.0.0".to_string(),
            cpu_percent: 0.0,
            ram_bytes: 0,
            tasks_started: self.tasks_started,
            tasks_succeeded: self.tasks_succeeded,
            tasks_failed: self.tasks_failed,
            cancellations: self.cancellations,
            context_count: self.contexts.len(),
        }
    }
}

pub fn fnv1a(bytes: &[u8]) -> u64 {
    let mut digest = 14695981039346656037u64;
    for byte in bytes {
        digest ^= *byte as u64;
        digest = digest.wrapping_mul(1099511628211u64);
    }
    digest
}

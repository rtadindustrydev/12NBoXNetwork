pub fn is_json_object_frame(data: &str) -> bool {
    let bytes = data.as_bytes();
    if bytes.len() < 2 || bytes.first() != Some(&b'{') || bytes.last() != Some(&b'}') {
        return false;
    }
    let mut quoted = false;
    let mut escaped = false;
    let mut openings = [0u8; 256];
    let mut depth = 0usize;
    for byte in bytes {
        if quoted {
            if escaped {
                escaped = false;
            } else if *byte == b'\\' {
                escaped = true;
            } else if *byte == b'"' {
                quoted = false;
            }
            continue;
        }
        match *byte {
            b'"' => quoted = true,
            b'{' | b'[' => {
                if depth == openings.len() {
                    return false;
                }
                openings[depth] = *byte;
                depth += 1;
            }
            b'}' | b']' => {
                if depth == 0
                    || (*byte == b'}' && openings[depth - 1] != b'{')
                    || (*byte == b']' && openings[depth - 1] != b'[')
                {
                    return false;
                }
                depth -= 1;
            }
            _ => {}
        }
    }
    !quoted && !escaped && depth == 0
}

#[cfg(test)]
mod tests {
    use super::is_json_object_frame;

    #[test]
    fn validates_bounded_object_frames() {
        assert!(is_json_object_frame(r#"{"schema_version":1}"#));
        assert!(!is_json_object_frame("[]"));
        assert!(!is_json_object_frame("{]"));
        assert!(!is_json_object_frame(r#"{"message":"unterminated}"#));
    }
}

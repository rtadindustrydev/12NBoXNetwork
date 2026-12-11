#[path = "../../../../core/native/rust/message_contract.rs"]
mod message_contract;
#[path = "../../../../core/native/rust/box_engine.rs"]
pub mod box_engine;

pub const BOX_ID: &str = "box10";
const MAX_MESSAGE_BYTES: usize = 65_536;

pub fn accept_json_message(data: &str) -> bool {
    data.len() <= MAX_MESSAGE_BYTES && message_contract::is_json_object_frame(data)
}

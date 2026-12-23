
from pydantic import BaseModel, Field

class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    conversation_id: int | None = None
    customer_name: str = "Demo Customer"
    phone: str = "demo-user"
    channel: str = "demo"

class ChatResponse(BaseModel):
    conversation_id: int
    reply: str
    action: str = "none"
    saved_record_id: int | None = None

class WhatsAppMessage(BaseModel):
    from_: str = Field(alias="from")
    text: str
    message_id: str | None = None


from pydantic import BaseModel, Field

class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    conversation_id: int | None = Field(default=None, gt=0)
    customer_name: str = Field(default="Demo Customer", max_length=160)
    phone: str = Field(default="demo-user", max_length=40)
    channel: str = Field(default="demo", min_length=1, max_length=30)

class ChatResponse(BaseModel):
    conversation_id: int
    reply: str
    action: str = "none"
    saved_record_id: int | None = None

class WhatsAppMessage(BaseModel):
    from_: str = Field(alias="from")
    text: str
    message_id: str | None = None

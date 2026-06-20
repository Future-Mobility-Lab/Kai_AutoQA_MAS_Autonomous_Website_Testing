from pydantic import BaseModel

class Step(BaseModel):
    step_number: int
    step_action: str

class Task(BaseModel):
    steps: list[Step]
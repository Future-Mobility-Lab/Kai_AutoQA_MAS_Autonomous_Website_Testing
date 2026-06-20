# my_controller.py
from browser_use.tools import action

@action("log_step_taken")
async def log_step_taken(context, file_path: str = "agent_logs.txt"):
    """
    Custom action to log model output to a file.
    """
    # ctx contains useful runtime info
    agent = context.agent
    model_output = getattr(agent, "model_output", None)

    with open(file_path, "a", encoding="utf-8") as f:
        f.write(f"\n--- Step ---\n{model_output}\n")

    print(f"✅ Logged step output to {file_path}")
    return {"logged": True}

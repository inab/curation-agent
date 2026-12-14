
from pydantic_ai import Agent
from curation_agent.provider import get_model

agent = Agent(
    model=get_model(),
    instructions=(
        "Always use the available tool to retrieve "
        "software information before answering."
    ),
)


@agent.tool_plain
def lookup_software(name: str) -> str:
    """Retrieve information about a software package."""

    print(f"TOOL CALLED: {name}")

    return (
        f"{name} has the internal identifier SW-84721."
    )


result = agent.run_sync(
    "What is the internal identifier of BLAST?"
)

print(result.output)
print(result.usage)

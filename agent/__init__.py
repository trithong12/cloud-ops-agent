"""Cloud Ops Multi-Agent package built on Google ADK.

Exports ``root_agent``, ``app``, and ``create_runner`` for ADK CLI, web UI,
and programmatic execution.
"""

from agent.agent import app, create_runner, get_initial_session_state, root_agent

__version__ = "0.1.0"

__all__ = [
    "__version__",
    "app",
    "create_runner",
    "get_initial_session_state",
    "root_agent",
]

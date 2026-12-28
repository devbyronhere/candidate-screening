"""The screening agent: state machine, field rules, gates, outcomes and reply checks.

Nothing in this package imports the web framework, SQLModel or ``screening.models``. It works on
plain Pydantic objects, so a later move to Django rewrites the routes and storage, never the
agent (docs/decisions/agent-logic-independent-of-framework.md). A test enforces the rule.
"""

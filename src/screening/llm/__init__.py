"""The Claude side: prompts, the call ladder and the gateway the agent talks to.

Only this package imports the Anthropic SDK. It never imports a web framework or the database
(docs/decisions/agent-logic-independent-of-framework.md).
"""

"""DEPRECATED: Use agent.compression.conversation instead.

This name is kept for backward compatibility. It is an alias of
``agent.compression.conversation`` itself (not a copy of its public names), so
private helpers stay importable and ``mock.patch("agent.conversation_compression.X")``
patches the code that actually runs.

The old import path is an alias of the new module, not a copy of its public
names: private helpers such as ``_CompressionLockLeaseRefresher`` stay
importable here, and ``patch("agent.conversation_compression.X")`` patches the
object the compression code actually uses.
"""

import sys

from agent.compression import conversation as _conversation

sys.modules[__name__] = _conversation

"""DEPRECATED: Use agent.compression.conversation instead.

This name is kept for backward compatibility. It is an alias of
``agent.compression.conversation`` itself (not a copy of its public names), so
private helpers stay importable and ``mock.patch("agent.conversation_compression.X")``
patches the code that actually runs.

The previous re-export form (``from agent.compression.conversation import *``)
could not satisfy both of those: ``import *`` honours that module's ``__all__``
and therefore dropped private names such as ``_CompressionLockLeaseRefresher``,
and even when a name was re-exported explicitly, patching the alias left the
real implementation module untouched. Aliasing the module object fixes both.
"""

import sys

from agent.compression import conversation as _conversation

sys.modules[__name__] = _conversation

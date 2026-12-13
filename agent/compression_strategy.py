"""DEPRECATED: Use agent.compression.strategy instead.

This module used to be a byte-identical copy of ``agent/compression/strategy.py``,
and ``agent/agent_init.py`` imported ``Compressor`` from *here* rather than from
the package. Two copies of the same file means a fix applied to the package
version silently never reaches the runtime — the classic fork-in-the-source-of-
truth defect. The file is now a module alias, the same pattern used by
``agent/context_compressor.py`` and ``agent/conversation_compression.py``, so
there is exactly one implementation and ``from agent.compression_strategy
import Compressor`` keeps working (including attribute patching, which a
``from ... import *`` re-export would not forward).
"""

import sys as _sys

from agent.compression import strategy as _strategy

_sys.modules[__name__] = _strategy

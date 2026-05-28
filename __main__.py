"""python -m meta_agent → 启动 MCP stdio server。"""

import asyncio
from meta_agent.server import main

asyncio.run(main())

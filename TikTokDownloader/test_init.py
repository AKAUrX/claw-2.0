import asyncio
import sys
from pathlib import Path

TKD_DIR = Path(__file__).parent
sys.path.insert(0, str(TKD_DIR / "src"))

from src.config import Parameter, Settings
from src.custom import PROJECT_ROOT
from src.manager import Database, DownloadRecorder
from src.module import Cookie
from src.record import BaseLogger
from src.tools import ColorfulConsole
from src.interface import Search
from src.models import VideoSearch

async def main():
    console = ColorfulConsole()
    settings = Settings(PROJECT_ROOT, console)
    cookie_obj = Cookie(settings, console)
    
    db = Database()
    await db.__aenter__()
    
    recorder = DownloadRecorder(db, False, console)
    
    settings_data = settings.read()
    cookie_file = TKD_DIR / "cookie.txt"
    cookie_str = cookie_file.read_text().strip() if cookie_file.exists() else ""
    settings_data["cookie"] = cookie_str
    settings_data["run_command"] = ""
    
    parameter = Parameter(
        settings,
        cookie_obj,
        logger=BaseLogger,
        console=console,
        recorder=recorder,
        **settings_data
    )
    parameter.set_headers_cookie()
    
    print("Parameter initialized successfully!")
    print(f"Cookie state: {parameter.cookie_state}")
    
    if cookie_str:
        model = VideoSearch(keyword="test", pages=1)
        search = Search(parameter, cookie=cookie_str, **model.model_dump())
        print(f"Search API: {search.api}")
        print("Initialization test passed!")
    else:
        print("No cookie found, skipping search test.")
    
    await db.__aexit__(None, None, None)

asyncio.run(main())

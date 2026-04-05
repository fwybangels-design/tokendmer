import asyncio
import queue
import threading

import database as db
from bot_manager import BotManager
from panel import Panel


def _start_event_loop(loop: asyncio.AbstractEventLoop):
    """Run the asyncio event loop forever in a background thread."""
    asyncio.set_event_loop(loop)
    loop.run_forever()


def main():
    db.init()

    log_queue: queue.Queue = queue.Queue()
    loop = asyncio.new_event_loop()
    bot_manager = BotManager(log_queue)

    # Start asyncio loop on a daemon thread so bots can run alongside the GUI
    t = threading.Thread(target=_start_event_loop, args=(loop,), daemon=True)
    t.start()

    # Launch the GUI on the main thread (required by tkinter)
    app = Panel(bot_manager, loop, log_queue)
    app.mainloop()

    # Shutdown: stop the event loop cleanly when the window is closed
    loop.call_soon_threadsafe(loop.stop)


if __name__ == "__main__":
    main()

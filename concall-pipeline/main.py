import logging
import uvicorn
from config import HOST, PORT

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
)

if __name__ == "__main__":
    uvicorn.run("serve.app:app", host=HOST, port=PORT, reload=False)
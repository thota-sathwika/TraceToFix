import os
from sie_sdk import SIEClient
from sie_sdk.types import Item
from sie_sdk.client.errors import RequestError

client = SIEClient(
    api_key=os.environ["SIE_API_KEY"],
    base_url="https://api.superlinked.com",
)

try:
    result = client.encode(
        "Snowflake/snowflake-arctic-embed-l-v2.0",
        Item(text="Find code related to a login bug"),
    )
    print(len(result["dense"]), "dimensions")
except RequestError as error:
    print(f"SIE returned HTTP {error.status_code}; error code: {error.code}")
    print(error)
    raise

import asyncio
import time

from src.curation_agent.observability import setup_observability
from src.curation_agent.retrieval.web import fetch_url


URL = "https://github.com/BackofenLab/IntaRNA"


async def main():

    results = []

    for i in range(3):

        start = time.perf_counter()

        result = await fetch_url(URL)

        elapsed = time.perf_counter() - start

        results.append(result)

        print(f"\nRequest {i + 1}")
        print(f"Success: {result.success}")
        print(f"Method: {result.method}")
        print(f"Content: {len(result.content)} chars")
        print(f"Elapsed: {elapsed:.3f} seconds")
        print(f"Errors: {result.errors}")

    if all(result.success for result in results):

        assert results[0] == results[1]
        assert results[1] == results[2]

        print("\nCached results are identical.")

    else:
        print("\nAt least one retrieval failed.")


if __name__ == "__main__":

    langfuse = setup_observability()

    try:
        asyncio.run(main())

    finally:
        if langfuse is not None:
            langfuse.flush()
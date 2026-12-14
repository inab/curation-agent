import asyncio
from pathlib import Path

from src.curation_agent.retrieval.web import fetch_url


URLS = [
    # Old academic software website
    "http://rna.informatik.uni-freiburg.de/IntaRNA/",

    # GitHub repository
    "https://github.com/BackofenLab/IntaRNA",

    # GitHub Pages documentation
    "https://backofenlab.github.io/IntaRNA/",

    # Bioconda
    "https://bioconda.github.io/recipes/intarna/README.html",

    # Galaxy
    (
        "https://usegalaxy.eu/root?"
        "tool_id=toolshed.g2.bx.psu.edu%2Frepos"
        "%2Frnateam%2Fintarna%2Fintarna%2F2.2.0"
    ),

    # Galaxy ToolShed
    "https://toolshed.g2.bx.psu.edu/repos/rnateam/intarna",

    # SourceForge
    "https://sourceforge.net/projects/samtools/",
]


async def main():

    output_dir = Path("results/retrieval_tests")
    output_dir.mkdir(parents=True, exist_ok=True)

    for i, url in enumerate(URLS):

        print("\n" + "=" * 70)
        print(f"URL: {url}")

        result = await fetch_url(url)

        print(f"Success: {result.success}")
        print(f"Method: {result.method}")
        print(f"Final URL: {result.final_url}")
        print(f"Title: {result.title}")
        print(f"HTTP status: {result.status_code}")
        print(f"Content length: {len(result.content)}")
        print(f"Links: {len(result.links)}")
        print(f"Truncated: {result.truncated}")
        print(f"Errors: {result.errors}")

        print("\nCONTENT PREVIEW:\n")
        print(result.content[:1000])

        print("\nFIRST FIVE LINKS:")

        for link in result.links[:5]:
            print(f"- {link.text}: {link.url}")

        path = output_dir / f"result_{i}.json"

        path.write_text(
            result.model_dump_json(indent=2),
            encoding="utf-8",
        )


if __name__ == "__main__":
    asyncio.run(main())
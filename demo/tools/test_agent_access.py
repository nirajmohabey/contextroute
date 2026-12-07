"""Test discovery, both read-only tools, citation lookup and an unknown ID over real HTTP."""
import asyncio
import socket
import sys
from pathlib import Path

from mcp import Client


async def verify(url: str) -> None:
    for mode in ("auto", "legacy"):
        async with Client(url, mode=mode, read_timeout_seconds=35) as client:
            listing = await client.list_tools()
            assert {tool.name for tool in listing.tools} == {"search_support", "get_passage"}
            assert all(tool.annotations.read_only_hint for tool in listing.tools)
            result = await client.call_tool("search_support", {"query": "Rate limits on the API", "strategy": "rrf"})
            assert not result.is_error, result.content
            data = result.structured_content
            assert data["strategy"] == "rrf" and data["results"]
            answer = data["answer"]
            source = await client.call_tool("get_passage", {"chunk_id": answer["citation_id"], "corpus_version": data["corpus_version"]})
            assert not source.is_error
            assert answer["text"] in source.structured_content["text"]
            assert source.structured_content["file"] == answer["file"]
            assert source.structured_content["corpus_version"] == data["corpus_version"]
            stale = await client.call_tool("get_passage", {"chunk_id": answer["citation_id"], "corpus_version": "0" * 64})
            assert stale.is_error
            lexical = await client.call_tool("search_support", {"query": "Rate limits on the API", "strategy": "lexical"})
            assert not lexical.is_error and lexical.structured_content["strategy"] == "lexical"
            missing = await client.call_tool("get_passage", {"chunk_id": "missing-passage"})
            assert missing.is_error
            print(f"{mode}: tool discovery, ranked search, citation round-trip and unknown ID passed")


async def main() -> None:
    if len(sys.argv) > 1:
        await verify(sys.argv[1])
        return
    import uvicorn

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from api.mcp import app

    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
        task = asyncio.create_task(server.serve(sockets=[listener]))
        try:
            async with asyncio.timeout(15):
                while not server.started:
                    if task.done():
                        await task
                        raise RuntimeError("Test server stopped during startup")
                    await asyncio.sleep(0.05)
            await verify(f"http://127.0.0.1:{port}/api/mcp")
        finally:
            server.should_exit = True
            await task


if __name__ == "__main__":
    asyncio.run(main())

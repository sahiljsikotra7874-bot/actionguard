import argparse
import asyncio
from pathlib import Path

from .session import Intent
from .proxy import ClientSession, mock, process, proxy, stdio_client


async def demo(policy, intent=Intent()):
    args = ["serve", "--policy", str(policy), "--intent", intent.mode]
    if intent.point is not None:
        args.extend(["--point", *map(str, intent.point)])
    if intent.require_inspection:
        args.append("--require-inspection")
    async with stdio_client(process(*args)) as streams:
        async with ClientSession(*streams) as client:
            await client.initialize()
            for name, args in [("inspect_target", {}), ("click", {"x": 12, "y": 8}),
                               ("inspect_target", {})]:
                reply = await client.call_tool(name, args)
                print(name, reply.content[0].text)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["demo", "serve", "mock", "windows", "windows-serve"], default="demo", nargs="?")
    parser.add_argument("--policy", type=Path, default=None)
    parser.add_argument("--intent", choices=["policy", "inspect-only", "click-once"], default="policy")
    parser.add_argument("--point", nargs=2, type=int, metavar=("X", "Y"))
    parser.add_argument("--require-inspection", action="store_true")
    options = parser.parse_args()
    try:
        intent = Intent(options.intent, tuple(options.point) if options.point else None,
                        options.require_inspection)
    except ValueError as error:
        parser.error(str(error))
    if options.mode == "mock" and intent != Intent():
        parser.error("Use serve to enforce session constraints")
    if options.mode.startswith("windows"):
        from .guard import run
        asyncio.run(run(options.policy or Path("policies/windows.yaml"),
                        options.mode == "windows-serve", intent))
        return
    options.policy = options.policy or Path("policies/default.yaml")
    asyncio.run(mock() if options.mode == "mock" else
                (demo if options.mode == "demo" else proxy)(options.policy, intent))


if __name__ == "__main__":
    main()

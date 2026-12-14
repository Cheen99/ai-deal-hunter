import asyncio, sys
sys.path.insert(0, ".")
from uagents import Agent, Bureau, Context, Protocol
from uagents_core.contrib.protocols.chat import ChatAcknowledgement, ChatMessage, TextContent, chat_protocol_spec
import agent as hunter

client = Agent(name="test-client", seed="test-client-seed", port=8002)
proto = Protocol(spec=chat_protocol_spec)
got = {}
sent = {"n": 0}

@client.on_interval(period=4.0)
async def ask(ctx: Context):
    if sent["n"] == 0:
        sent["n"] = 1
        ctx.logger.info("sending first message")
        await ctx.send(hunter.agent.address, ChatMessage(content=[TextContent(type="text", text="I use Gemini and ChatGPT, free only, medium risk")]))

@proto.on_message(ChatMessage)
async def on_reply(ctx: Context, sender: str, msg: ChatMessage):
    await ctx.send(sender, ChatAcknowledgement(acknowledged_msg_id=msg.msg_id))
    text = "\n".join(i.text for i in msg.content if isinstance(i, TextContent))
    if "Claim checklist" in text:
        print("=== SECOND REPLY (checklist) ==="); print(text[:900]); got["checklist"] = True
    elif "AI deals" in text:
        print("=== FIRST REPLY (deal list) ==="); print(text[:1200]); got["list"] = True
        await ctx.send(hunter.agent.address, ChatMessage(content=[TextContent(type="text", text="checklist 1")]))

@proto.on_message(ChatAcknowledgement)
async def on_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
    ctx.logger.info("ack received")

client.include(proto, publish_manifest=False)

async def main():
    bureau = Bureau(port=8003)
    bureau.add(hunter.agent); bureau.add(client)
    task = asyncio.create_task(bureau.run_async())
    for _ in range(40):
        await asyncio.sleep(1)
        if got.get("checklist"): break
    print("ROUNDTRIP OK" if got.get("list") and got.get("checklist") else f"ROUNDTRIP INCOMPLETE {got}")
    task.cancel()

asyncio.run(main())

import discord
import os
import json
import asyncio
from dotenv import load_dotenv

load_dotenv()

SOURCE_BOT_TOKEN = os.getenv('SOURCE_BOT_TOKEN')
TARGET_BOT_TOKEN = os.getenv('TARGET_BOT_TOKEN')
SOURCE_GUILD_ID = int(os.getenv('SOURCE_GUILD_ID'))
TARGET_GUILD_ID = int(os.getenv('TARGET_GUILD_ID'))

# Data storage
server_structure = {
    "categories": [],
    "channels": []
}

# --- PHASE 1: FETCH FROM SOURCE ---
class SourceFetcher(discord.Client):
    async def on_ready(self):
        print(f'Logged in as Source Bot: {self.user}')
        guild = self.get_guild(SOURCE_GUILD_ID)
        if not guild:
            print("Could not find source guild.")
            await self.close()
            return

        print("Fetching source server structure...")
        
        # Sort channels by position
        channels = sorted(guild.channels, key=lambda c: c.position)
        
        for channel in channels:
            if isinstance(channel, discord.CategoryChannel):
                server_structure["categories"].append({
                    "id": channel.id,
                    "name": channel.name,
                    "position": channel.position
                })
            elif isinstance(channel, discord.TextChannel):
                server_structure["channels"].append({
                    "id": channel.id,
                    "name": channel.name,
                    "category_id": channel.category_id,
                    "position": channel.position,
                    "topic": channel.topic,
                    "nsfw": channel.nsfw,
                    "slowmode_delay": channel.slowmode_delay
                })
        
        print(f"Fetched {len(server_structure['categories'])} categories and {len(server_structure['channels'])} channels.")
        await self.close()

# --- PHASE 2: APPLY TO TARGET ---
class TargetApplier(discord.Client):
    async def on_ready(self):
        print(f'Logged in as Target Bot: {self.user}')
        guild = self.get_guild(TARGET_GUILD_ID)
        if not guild:
            print("Could not find target guild.")
            await self.close()
            return

        print("WARNING: This will DELETE ALL channels in the target server.")
        
        # 1. Delete all channels
        print("Deleting channels in target server...")
        for channel in guild.channels:
            try:
                await channel.delete()
                print(f"Deleted {channel.name}")
            except Exception as e:
                print(f"Failed to delete {channel.name}: {e}")

        # 2. Recreate Structure
        print("Cloning structure...")
        category_mapping = {} # source_id -> target_object
        channel_mapping = {} # source_id -> {webhook_url, target_id}

        # Create Categories
        for cat_data in server_structure["categories"]:
            try:
                new_category = await guild.create_category(
                    name=cat_data["name"],
                    position=cat_data["position"]
                )
                category_mapping[cat_data["id"]] = new_category
                print(f"Created category: {cat_data['name']}")
                await asyncio.sleep(1) # Rate limit safety
            except Exception as e:
                print(f"Failed to create category {cat_data['name']}: {e}")

        # Create Channels
        for chan_data in server_structure["channels"]:
            try:
                target_category = category_mapping.get(chan_data["category_id"])
                
                new_channel = await guild.create_text_channel(
                    name=chan_data["name"],
                    category=target_category,
                    position=chan_data["position"],
                    topic=chan_data["topic"],
                    nsfw=chan_data["nsfw"],
                    slowmode_delay=chan_data["slowmode_delay"]
                )
                
                # Create Webhook
                webhook = await new_channel.create_webhook(name="Mirror Webhook")
                
                channel_mapping[str(chan_data["id"])] = {
                    "target_channel_id": new_channel.id,
                    "webhook_url": webhook.url
                }
                print(f"Created channel: {chan_data['name']}")
                
                # Sleep to avoid rate limits
                print("Waiting 5s to avoid rate limits...")
                await asyncio.sleep(5)

            except Exception as e:
                print(f"Failed to create channel {chan_data['name']}: {e}")
                await asyncio.sleep(5)

        # 3. Save Mapping
        with open('mapping.json', 'w') as f:
            json.dump(channel_mapping, f, indent=4)
        
        print("Setup complete! Mapping saved to mapping.json")
        await self.close()

async def main():
    # Run Source Fetcher
    intents = discord.Intents.default()
    intents.guilds = True
    
    source_client = SourceFetcher(intents=intents)
    await source_client.start(SOURCE_BOT_TOKEN)

    # Run Target Applier
    target_client = TargetApplier(intents=intents)
    await target_client.start(TARGET_BOT_TOKEN)

if __name__ == "__main__":
    asyncio.run(main())

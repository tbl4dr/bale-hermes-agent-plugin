# Bale Plugin/Platform For hermes agent

[Bale](https://bale.ai) gateway adapter for [Hermes Agent](https://github.com/NousResearch/hermes-agent). Connects to Bale and relays messages (currently only as text) between Bale chats and the Hermes agent, create a bot with @BotFather, put its token and your numeric user ID into Hermes, and use.


## Files

```
.hermes/
├── plugins/                
│   ├── bale/               
|   |   |__init__.py
|   |   |__plugin.yaml
│   └── ...                 
└── ...
```

| File | Purpose |
|---|---|
| `__init__.py` | Tool schema, handler, and `register(ctx)` entry point |
| `plugin.yaml` | Plugin manifest `name, tools, env vars, Hermes version` |

For a full multi-file tutorial that also covers hooks, CLI commands, and data
files, see [Build a Hermes Plugin](https://hermes-agent.nousresearch.com/docs/guides/build-a-hermes-plugin).


## Step 1: Create a Bot via BotFather (BALE_BOT_TOKEN_BOT_TOKEN)

Every Bale bot requires an API token issued by [@BotFather](https://web.bale.ai/@botfather), Bale's official bot management tool.

1. Open Bale and search for **@BotFather**
2. Send `/newbot`
3. Choose a **display name** (e.g., "Hermes Agent") — this can be anything
4. Choose a **username** — this must be unique and end in `bot` (e.g., `my_hermes_bot`)
5. BotFather replies with your **API token**. It looks like this:

```
987654321:xYZdefGHIjklMNOpqrSTUvwABC
```
Keep your bot token secret. Anyone with this token can control your bot. If it leaks, revoke it immediately via `/revoke` in BotFather.

## Step 2: Find Your User ID (BALE_ALLOWED_USERS, BALE_HOME_CHANNEL)

Hermes Agent uses numeric Bale user IDs to control access. Your user ID is **not** your username — it's a number like `123456789`.

Message @userinfo_idbot , it instantly replies with your user ID.

Save this number; you'll need it for the next step.


## Final Step : Clone and Config

```bash
git clone https://github.com/tbl4dr/bale-hermes-agent-plugin.git ~/.hermes/plugins/bale

hermes plugins enable bale
hermes plugins config bale
```

## Con­fig­u­ra­tion detail

| Con­fig­u­ra­tion detail | What it contains | How to get it
|---|---|---|
| `BALE_BOT_TOKEN_BOT_TOKEN` | Secret API token for your Bale bot | @BotFather sends it after you create the bot with /newbot
| `BALE_ALLOWED_USERS` | Your numeric Bale user ID | Send @user­in­fobot or @userinfo_idbot a message to get your user ID
| `BALE_HOME_CHANNEL` | Publicly visible username of the bot that ends in “bot” | Choose it when creating the bot with @BotFather


## Checking a change

```bash
hermes plugins doctor --ci bale
hermes plugins validate <~/.hermes/plugins/bale>
hermes gateway restart
hermes gateway status
```


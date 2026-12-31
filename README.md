# Eva: a personal assistant that lives in your terminal

Eva keeps your plans, deadlines, goals and focus sessions in one place. You type a task the way you would say it, and she works out the date. She runs on your own computer, and you can chat with her through a local AI model.

![Main screen](docs/home.png)

> The interface is in Russian. Commands below are shown as you type them, with a translation.

## The idea

Planner apps ask you to click through forms, and AI assistants send your life to someone else's server. Eva tries a third way:

- **Fast.** One command, `eva`, shows what matters today.
- **Private.** Tasks, goals and chats stay on your machine.
- **Useful without AI.** Dates, reminders and calculations are plain code, so they are instant and predictable. The model is used only where language helps: conversation and splitting a task into steps.

## Quick start

You need Linux and Python 3.11 or newer.

```bash
git clone https://github.com/megaknight777/eva-terminal
cd eva-terminal
python3 eva.py install
eva
```

On the first run Eva asks a few questions: her name, your currency, workout days and main goal. You can skip any of them.

To chat with her, add [Ollama](https://ollama.com) and a model. Everything else works without it.

```bash
curl -fsSL https://ollama.com/install.sh | sh
ollama pull qwen3.5:4b
```

## What you can do

| Type this | What happens |
|---|---|
| `добавь отчёт в пятницу в 18:00` | adds "report", due Friday at 18:00 |
| `добавь зарядка каждый день в 8` | adds a task that repeats every day at 8:00 |
| `план` / `готово 1` / `срок 1 завтра` / `отмена` | list tasks, finish one, move it to tomorrow, undo |
| `шаги 1` | the model splits task 1 into small steps |
| `сейчас` / `фокус 25` | shows the next step, starts a 25-minute timer |
| `утро` / `вечер` | morning summary, evening review of unfinished tasks |
| `цель новая Ноутбук` / `цель +50к` | sets a savings goal, adds money to it |
| `тренировка` | bodyweight workout, with a dragon that appears over 36 sessions |
| `новости` | headlines from the RSS feeds you choose |
| `сеть 192.168.1.0/24 4` / `тест` | splits a network into 4 subnets, runs a subnetting quiz |
| `телеграм` | connects a Telegram bot for reminders and quick notes |

Press Tab to complete a command after `/`. Type `помощь` for the full list. Anything that isn't a command goes to the chat.

## Tech stack

| Part | Choice | Why |
|---|---|---|
| Language | Python 3, standard library only | nothing to install, one file to copy |
| AI | Ollama with Qwen3.5 4B | runs locally on a laptop without a GPU |
| Storage | JSON files | easy to read, back up and edit by hand |
| Reminders | systemd user timer | already part of most Linux systems |
| Phone access | Telegram Bot API | works on any phone, no app to build |
| News | RSS | open format, no API keys |
| Interface | ANSI colours, `readline` | works in any modern terminal |
| Tests | `unittest` | comes with Python |

Pillow is optional and needed only to show your own goal picture in the terminal.

## How it works

```mermaid
flowchart TD
    A[You type a line] --> B{Known command?}
    B -- yes --> C[Run Python code]
    B -- no --> D{Crisis phrase?}
    D -- yes --> E[Fixed reply with help contacts]
    D -- no --> F{Greeting or thanks?}
    F -- yes --> G[Instant ready reply]
    F -- no --> H[Add only relevant facts]
    H --> I[Local model through Ollama]
    C --> J[(JSON file)]
    K[systemd timer, every minute] --> J
    K --> L[Telegram or desktop notification]
```

**Understanding dates.** Regular expressions find phrases such as "tomorrow", "on Friday", "every Tuesday" or "in 2 hours" and turn them into a real date. The rest of the line becomes the task title.

**Talking to the model.** Small models get confused when they receive everything at once. Eva checks what the message is about and adds only matching facts: tasks for a question about plans, savings for a question about the goal. The answer is streamed word by word.

**Keeping data safe.** The main window and the reminder timer can write at the same time. Each change takes a file lock, reads the latest data, writes a temporary file and then swaps it in with one atomic operation. A crash in the middle can't leave a half-written file.

**Reminders.** Every minute systemd starts Eva for a moment. She checks deadlines, sends what is due, remembers what was already sent and exits. The computer has to be on.

**Untrusted text.** News, model answers and Telegram messages could contain hidden codes that control the terminal, so they are cleaned before printing. The bot answers only the chat it was paired with.

**Pictures in a terminal.** One character cell shows two pixels: the upper half block `▀` uses the text colour for the top pixel and the background colour for the bottom one. The dragon is drawn with Braille characters, eight dots per cell.

## Make it yours

Run `/настройка` for the setup questions, or edit `~/.config/eva/config.json`. See [config.example.json](config.example.json).

| Field | Meaning |
|---|---|
| `assistant` | the assistant's name |
| `about` | a few words about you, used only by the local model |
| `currency` | currency sign for goals |
| `workout_days` | training days, 0 is Monday, `[]` turns them off |
| `feeds` | news topics and their RSS links |
| `watch` | words to follow across all feeds |
| `help_lines` | who to contact in a hard moment; add a helpline for your country |

Her character is the `BASE` text in `eva.py`, and the workout plan is the `WK` list.

## Privacy

| What | Where |
|---|---|
| Tasks and goals | `~/.local/share/eva/data.json` |
| Settings | `~/.config/eva/config.json` |
| Telegram key | `~/.config/eva/telegram.json`, readable only by your user |

Chats are not saved. Eva goes online for RSS news and, if you connect a bot, for Telegram. In that case reminders and bot replies pass through Telegram's servers. `eva uninstall` removes the program and the Telegram key and keeps your tasks.

## Limits

- The interface and date parser understand Russian only.
- Background reminders need Linux with systemd.
- A 4B model makes mistakes, so check anything important.
- Eva is not a doctor or a therapist. If things are hard, talk to a real person: [findahelpline.com](https://findahelpline.com) lists helplines by country.

## Tests

```bash
python3 -m unittest discover tests
```

They cover date parsing, repeating tasks, undo, goals, subnets, text cleaning and the rule that crisis messages never go to the model.

## Licence

[MIT](LICENSE)

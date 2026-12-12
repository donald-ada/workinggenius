#!/usr/bin/env python3
"""The builder's judge, as a SubagentStop command hook registered by /enable —
by invocation, never by installation, so a session that never typed it has no
judge.

Reads the hook's JSON on stdin. A fast model reads the builder's hand-back —
that message alone, never the rest of the transcript — against one condition, and only a
clear "ok: false" blocks: exit 2 with the reason on stderr, which Claude Code
hands back as the next instruction. Every failure of the judge's own — no
`claude` on the path, a timeout, unparsable output — allows the stop: a judge
that fails closed would hold a session hostage to its own plumbing.

The judgment is the model's, and no line is read from or written to any file
of the work.
"""
import json
import os
import re
import subprocess
import sys
import tempfile

MODEL = 'haiku'
NESTED_TIMEOUT = 45
MESSAGE_TAIL = 6000

BUILDER = (
    'A builder subagent is finishing; below is what it hands back. Decide one thing: does it claim the slice '
    'is done, built, implemented, passing or complete while carrying no line that names a command and what '
    'it showed for its criteria? If yes, answer {"ok": false, "reason": "Hand back evidence, not a claim: per '
    'criterion, the command and what it showed — or the stop, with what it changes and your recommendation."}. '
    'If it hands back per-criterion command-and-result lines, or a stop — a discovery, what it changes, a '
    'recommendation — or a named blocker it cannot work around, answer {"ok": true}. Respond with that JSON only.'
)


def ask(condition, message):
    prompt = f'{condition}\n\n<message>\n{message}\n</message>'
    # Not --bare: that mode reads no OAuth login, so it fails for everyone on a subscription
    # (measured: api_error, zero tokens). Instead: no hooks, no skills, no tools, no MCP, and a
    # neutral cwd so the project's instruction files stay out of the judge's context.
    r = subprocess.run(
        ['claude', '-p', prompt, '--model', MODEL, '--max-turns', '1', '--output-format', 'json',
         '--settings', '{"disableAllHooks": true}', '--disable-slash-commands', '--strict-mcp-config',
         '--tools', ''],
        capture_output=True, text=True, timeout=NESTED_TIMEOUT, stdin=subprocess.DEVNULL,
        cwd=tempfile.gettempdir())
    result = json.loads(r.stdout).get('result') or ''
    m = re.search(r'\{.*\}', result, re.S)
    return json.loads(m.group(0)) if m else {}


def handback(data):
    """The builder's hand-back. In auto mode (Claude Code 2.1.271 and later) a subagent delivers its report
    through the SubagentHandback tool, and last_assistant_message is then only its closing text, so the
    report is that call's message input, the last one in the agent's own transcript. Otherwise the report
    is the last message. Either way the judge reads the hand-back alone, never the rest of the transcript."""
    message = (data.get('last_assistant_message') or '').strip()
    path = data.get('agent_transcript_path')
    if not path:
        return message
    report = None
    try:
        with open(os.path.expanduser(path), encoding='utf-8') as f:
            for line in f:
                if 'SubagentHandback' not in line:
                    continue
                try:
                    entry = json.loads(line)
                except ValueError:
                    continue
                content = (entry.get('message') or {}).get('content')
                if not isinstance(content, list):
                    continue
                for block in content:
                    if (isinstance(block, dict) and block.get('type') == 'tool_use'
                            and block.get('name') == 'SubagentHandback'):
                        report = str((block.get('input') or {}).get('message') or '').strip() or report
    except OSError:
        return message
    return report or message


def log(line):
    path = os.environ.get('WG_STOP_JUDGE_LOG')
    if path:
        try:
            with open(path, 'a', encoding='utf-8') as f:
                f.write(line + '\n')
        except OSError:
            pass


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        return 0
    if data.get('hook_event_name') != 'SubagentStop' or 'builder' not in (data.get('agent_type') or ''):
        return 0
    if data.get('stop_hook_active'):
        log('SubagentStop allow: stop_hook_active')
        return 0
    message = handback(data)
    if not message:
        return 0
    try:
        verdict = ask(BUILDER, message[-MESSAGE_TAIL:])
    except Exception as e:
        log(f'SubagentStop allow: judge failed ({type(e).__name__})')
        return 0
    if verdict.get('ok') is False and verdict.get('reason'):
        log(f'SubagentStop block: {verdict["reason"]}')
        sys.stderr.write(str(verdict['reason']))
        return 2
    log(f'SubagentStop allow: {verdict.get("reason", "ok")}')
    return 0


if __name__ == '__main__':
    sys.exit(main())

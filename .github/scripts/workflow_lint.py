#!/usr/bin/env python3
"""Hosted-runner guard: fail when a workflow job runs on a GitHub-hosted runner
(ubuntu-*, windows-*, macos-*) without a reasoned, minute-estimated exemption.

It reads each job's real `runs-on` node from the parsed YAML (block or flow style,
scalar, sequence, indentless sequence, or labels mapping), so shell text and
comments never count as runner declarations.

Exemption, on the `runs-on` line or the line above it:
  # hosted-ok: <reason>; est-min-month: <N>

Rules:
  * a selection that includes the literal `self-hosted` label is self-hosted: allowed;
  * a hosted label (ubuntu-*, windows-*, macos-*) needs the exemption;
  * a selection with an unresolved expression and no literal `self-hosted` label
    (for example ${{ matrix.os }}) needs the exemption;
  * any other plain label with no `self-hosted` (for example a larger runner) needs the
    exemption, because it may bill hosted minutes;
  * hosted-ok without est-min-month fails, and so does an empty or <reason> placeholder reason
    (reported as an invalid reason, not as a missing estimate).
"""
import os
import re
import sys

import yaml

HOSTED = re.compile(r"^(?:ubuntu|windows|macos)-[a-z0-9][a-z0-9.\-]*$", re.I)
EXEMPT = re.compile(r"#\s*hosted-ok:\s*\S")
PLACEHOLDER = re.compile(r"^<[^>]*>$")
ESTIMATE_SPLIT = re.compile(r";\s*(?=est-min-month\s*:)", re.I)
ESTIMATE_FIELD = re.compile(r"^est-min-month\s*:\s*\d+$", re.I)
EXEMPT_BODY = re.compile(r"#\s*hosted-ok:(?P<body>.*)$")


def estimate_state(comment):
    """Return 'ok', 'bad-reason' (empty or the <reason> template), 'bad-estimate'
    (est-min-month given more than once) or 'no-estimate' (missing or malformed)."""
    match = EXEMPT_BODY.search(comment)
    if not match:
        return "no-estimate"
    parts = ESTIMATE_SPLIT.split(match.group("body").strip())
    reason = re.sub(r"^[\s;]+|[\s;]+$", "", parts[0])
    # The reason is judged on its own, whatever the estimate looks like.
    if not reason or PLACEHOLDER.match(reason) or re.match(r"est-min-month\s*:", reason, re.I):
        return "bad-reason"
    fields = [p.strip().rstrip(";").strip() for p in parts[1:]]
    if len(fields) > 1:
        return "bad-estimate"
    if len(fields) == 1 and ESTIMATE_FIELD.match(fields[0]):
        return "ok"
    return "no-estimate"


def labels(node):
    """Return the scalar label strings in a runs-on node."""
    if isinstance(node, yaml.ScalarNode):
        return [node.value]
    if isinstance(node, yaml.SequenceNode):
        out = []
        for item in node.value:
            out.extend(labels(item))
        return out
    if isinstance(node, yaml.MappingNode):
        out = []
        for key, value in node.value:
            if key.value == "labels":
                out.extend(labels(value))
            elif key.value == "group":
                out.append("group:" + (value.value if isinstance(value, yaml.ScalarNode) else "?"))
        return out
    return []


def classify(values):
    """Return 'self-hosted', 'hosted', 'expression' or 'other'."""
    plain = [v.strip() for v in values]
    if any(v.lower() == "self-hosted" for v in plain):
        return "self-hosted", None
    for v in plain:
        if HOSTED.match(v):
            return "hosted", v
    for v in plain:
        if "${{" in v:
            return "expression", v
    if any(v.startswith("group:") for v in plain):
        return "other", ",".join(plain)
    return "other", ",".join(plain)


def _content_start(text, lo, hi):
    """Skip anchor/tag properties, spaces, newlines and comment lines; return where content starts."""
    pos = lo
    while pos < hi:
        ch = text[pos]
        if ch in "&!":
            while pos < hi and not text[pos].isspace():
                pos += 1
        elif ch in " \t\r\n":
            pos += 1
        elif ch == "#" and (pos == lo or text[pos - 1].isspace()):
            newline = text.find("\n", pos, hi)
            pos = hi if newline == -1 else newline + 1
        else:
            break
    return pos


def scalar_spans(root, text=None):
    """Character spans of every scalar node, so a # inside a scalar is never a comment."""
    spans = []
    seen = set()
    stack = [root]
    while stack:
        node = stack.pop()
        if id(node) in seen:
            continue
        seen.add(id(node))
        if isinstance(node, yaml.ScalarNode):
            lo, hi = node.start_mark.index, node.end_mark.index
            if node.style not in ("|", ">") and text is not None and text[lo:lo + 1] in ("&", "!"):
                # Anchor and tag properties, and a comment after them, come before the
                # content: `runs-on: &r  # hosted-ok: ...` then the value on the next line.
                lo = _content_start(text, lo, hi)
            if node.style in ("|", ">") and text is not None:
                # A block scalar's header line (`run: | # note`) is YAML, not scalar content:
                # a genuine comment there must stay visible. Content starts on the next line.
                newline = text.find("\n", lo, hi)
                lo = hi if newline == -1 else newline + 1
            spans.append((lo, hi))
        elif isinstance(node, yaml.SequenceNode):
            stack.extend(node.value)
        elif isinstance(node, yaml.MappingNode):
            for k, v in node.value:
                stack.extend((k, v))
    return spans


def duplicate_keys(root):
    """Return (line, key) for every repeated scalar key inside one mapping."""
    found = []
    seen = set()
    stack = [root]
    while stack:
        node = stack.pop()
        if id(node) in seen:
            continue
        seen.add(id(node))
        if isinstance(node, yaml.SequenceNode):
            stack.extend(node.value)
        elif isinstance(node, yaml.MappingNode):
            keys = set()
            for k, v in node.value:
                if isinstance(k, yaml.ScalarNode):
                    if k.value in keys:
                        found.append((k.start_mark.line + 1, k.value))
                    keys.add(k.value)
                stack.extend((k, v))
    return found


def comments_by_line(text, spans):
    """Map 0-based line number to (comment text, comment_only) for genuine YAML comments."""
    out = {}
    offset = 0
    for number, line in enumerate(text.splitlines(keepends=True)):
        for match in re.finditer(r"#", line):
            pos = offset + match.start()
            if match.start() > 0 and not line[match.start() - 1].isspace():
                continue
            if any(lo <= pos < hi for lo, hi in spans):
                continue
            out[number] = (line[match.start():].rstrip("\r\n"), line[:match.start()].strip() == "")
            break
        offset += len(line)
    return out


def exemption_line(comments, line_no):
    """Line holding the genuine comment bound to a runs-on on line_no, or None.

    A same-line comment wins; otherwise a comment-only line directly above.
    """
    own = comments.get(line_no)
    if own and EXEMPT.search(own[0]):
        return line_no
    above = comments.get(line_no - 1)
    if above and above[1] and EXEMPT.search(above[0]):
        return line_no - 1
    return None


def check_text(path, text):
    """Return (allowed, missing, bad) message lists for one workflow's text."""
    allowed, missing, bad = [], [], []
    try:
        root = yaml.compose(text, Loader=yaml.SafeLoader)
    except yaml.YAMLError as err:
        bad.append(f"{path}: not valid YAML: {err}")
        return allowed, missing, bad
    if root is None:
        return allowed, missing, bad
    for line, key in duplicate_keys(root):
        bad.append(f"{path}:{line}: duplicate mapping key '{key}' (earlier value would be silently dropped)")
    if bad:
        return allowed, missing, bad
    if not isinstance(root, yaml.MappingNode):
        return allowed, missing, bad
    jobs = None
    for key, value in root.value:
        if key.value == "jobs" and isinstance(value, yaml.MappingNode):
            jobs = value
    if jobs is None:
        return allowed, missing, bad
    comments = comments_by_line(text, scalar_spans(root, text))
    decls = []  # (where, exemption line or None)
    for job_key, job in jobs.value:
        if not isinstance(job, yaml.MappingNode):
            continue
        for key, value in job.value:
            if key.value != "runs-on":
                continue
            kind, label = classify(labels(value))
            if kind == "self-hosted":
                continue
            line_no = key.start_mark.line
            where = f"{path}:{line_no + 1} (job {job_key.value}, {kind}{': ' + label if label else ''})"
            decls.append((where, exemption_line(comments, line_no)))
    uses = {}
    for _, ex in decls:
        if ex is not None:
            uses[ex] = uses.get(ex, 0) + 1
    for where, ex in decls:
        if ex is None:
            bad.append(where)
        elif uses[ex] > 1:
            bad.append(f"{where}: one hosted-ok comment cannot cover more than one job; give each job its own")
        else:
            state = estimate_state(comments[ex][0])
            if state == "ok":
                allowed.append(f"{where}: allowed")
            elif state == "bad-estimate":
                bad.append(f"{where}: est-min-month is given more than once; give exactly one estimate")
            elif state == "bad-reason":
                bad.append(f"{where}: hosted-ok reason is empty or still the <reason> placeholder; write the real reason")
            else:
                missing.append(where)
    return allowed, missing, bad


def workflow_files(directory):
    """Every .yml and .yaml file in the workflows directory, dot-prefixed names included."""
    try:
        names = os.listdir(directory)
    except FileNotFoundError:
        return []
    return sorted(
        os.path.join(directory, n)
        for n in names
        if n.lower().endswith((".yml", ".yaml")) and os.path.isfile(os.path.join(directory, n))
    )


def main():
    files = workflow_files(".github/workflows")
    allowed, missing, bad = [], [], []
    for path in files:
        with open(path, encoding="utf-8") as handle:
            a, m, b = check_text(path, handle.read())
        allowed += a
        missing += m
        bad += b
    print("\n".join(allowed))
    if missing:
        print("hosted-ok is missing a monthly minute estimate.")
        print("Every hosted-ok opt-out must use: # hosted-ok: <reason>; est-min-month: <N>")
        print("\n".join(missing))
    if bad:
        print("Workflow uses a runner that may spend GitHub-hosted Actions minutes:")
        print("\n".join(bad))
        print('Use runs-on: [self-hosted, tai-build-02], or add "# hosted-ok: <reason>; est-min-month: <N>" on the runs-on line or the line above it.')
    if missing or bad:
        return 1
    print(f"OK: {len(files)} workflow files, no hosted runner without a hosted-ok reason and est-min-month.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

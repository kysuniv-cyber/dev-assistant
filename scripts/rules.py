"""Verdict functions. Pure: no file access, no printing.

Each returns None (no objection), deny(reason) or ask(reason).
Paths arrive normalized: absolute, lower-case, forward slashes, no '..'.
"""
import posixpath
import re
import shlex
from fnmatch import fnmatchcase

SEPARATORS = ";&|()\n"
PUNCTUATION = SEPARATORS + "<>"
# Words that may precede the real command name.
PREFIXES = {"sudo", "env", "time", "nohup", "command", "then", "do", "else", "{", "}", "!"}
SHELLS = {"bash", "sh", "zsh", "powershell", "pwsh", "cmd"}
DELETERS = {"rm", "rmdir", "rd", "del", "erase", "remove-item", "ri"}
WRITERS = {"cp", "mv", "copy", "move", "copy-item", "move-item", "tee", "tee-object",
           "set-content", "add-content", "clear-content", "out-file", "truncate"}
READERS = {"cat", "type", "get-content", "gc", "head", "tail", "less", "more", "bat",
           "nl", "strings", "xxd", "base64"}
# Their first plain argument is a search pattern or script, not a file.
SEARCHERS = {"grep", "rg", "findstr", "select-string", "sls", "sed", "awk"}
HOME_VARS = re.compile(r"^(\$\{?home\}?|\$env:(userprofile|home)|%userprofile%)(?=/|$)", re.I)


def deny(reason):
    return ("deny", reason)


def ask(reason):
    return ("ask", reason)


def strictest(verdicts):
    found = [v for v in verdicts if v]
    return next((v for v in found if v[0] == "deny"), found[0] if found else None)


def check_command(command, config):
    """Judge a Bash or PowerShell command string (raw, not normalized)."""
    verdicts = [_check_segment(words, redirects, config)
                for words, redirects in _segments(command)]
    for key, make in (("deny_command_patterns", deny), ("ask_command_patterns", ask)):
        verdicts += [make(f"프로젝트 규칙과 일치: {p}")
                     for p in config[key] if re.search(p, command, re.I)]
    return strictest(verdicts)


def check_file(action, path, config):
    """Judge access to one file. action is "read" or "write"."""
    name = posixpath.basename(path)
    if _is_secret(name, config):
        if action == "read":
            return deny(f"비밀 파일 읽기: {name}")
        return ask(f"비밀 파일 수정: {name}")
    if action == "write":
        if "/.git/" in path + "/":
            return ask(f"Git 내부 파일 수정: {path}")
        if any(fnmatchcase(path, p) for p in config["protected_patterns"]):
            return ask(f"보호 파일 수정: {path}")
    return None


def check_scope(path, project_dir, exempt):
    """Ask before writing outside project_dir, unless path matches an exempt pattern."""
    if path == project_dir or path.startswith(project_dir.rstrip("/") + "/"):
        return None
    if any(fnmatchcase(path, p) for p in exempt):
        return None
    return ask(f"프로젝트 밖 파일 수정: {path}")


def _tokens(command):
    """Shell-like split that keeps quoted text together and operators apart."""
    text = re.sub(r"\\\r?\n", " ", command)          # line continuation
    text = re.sub(r"\\(?![\"'])", "/", text)         # Windows paths; keep \" escapes
    lexer = shlex.shlex(text, posix=True, punctuation_chars=PUNCTUATION)
    lexer.whitespace = " \t\r"
    lexer.whitespace_split = True
    lexer.commenters = ""
    try:
        return list(lexer)
    except ValueError:  # unbalanced quotes (heredoc, PowerShell syntax): split roughly
        return re.findall(r"[;&|()\n<>]+|[^\s;&|()<>\"']+", text)


def _segments(command):
    """Yield (words, redirects) for each simple command."""
    words, redirects, operator = [], [], None
    for token in _tokens(command):
        if token and all(c in PUNCTUATION for c in token):
            if "<" in token or ">" in token:
                operator = token
                continue
            if words or redirects:
                yield words, redirects
            words, redirects, operator = [], [], None
        elif operator:
            redirects.append((operator, token))
            operator = None
        else:
            words.append(token)
    if words or redirects:
        yield words, redirects


def _check_segment(words, redirects, config):
    verdicts = []
    for operator, target in redirects:
        if ">" in operator:
            verdicts.append(check_file("write", _clean(target, config), config))
        elif _is_secret(_name(target), config):
            verdicts.append(deny(f"비밀 파일 읽기: {target}"))

    while words and (words[0].lower() in PREFIXES or re.match(r"[A-Za-z_]\w*=", words[0])):
        words = words[1:]
    if words:
        program = _name(words[0]).removesuffix(".exe")
        verdicts.append(_check_program(program, words[1:], config))
    return strictest(verdicts)


def _check_program(program, args, config):
    flags = [a.lower() for a in args if a.startswith("-")]

    if program in SHELLS:  # bash -c "...", powershell -Command "...", cmd /c ...
        for i, arg in enumerate(args):
            if arg.lower() in ("-c", "-lc", "-command", "/c", "//c"):
                return check_command(" ".join(args[i + 1:]), config)
        return None
    if program == "git":
        return _check_git(args)
    if program in ("diskpart", "format-volume", "clear-disk") or program.startswith("mkfs"):
        return deny(f"디스크 포맷/파티션 명령: {program}")
    if program == "format" and any(re.fullmatch(r"[a-zA-Z]:/?", a) for a in args):
        return deny("드라이브 포맷")
    if program == "find" and "-delete" in flags:
        return ask("find -delete (재귀 삭제)")
    if program in DELETERS:
        return _check_delete(program, args, config)

    in_place = program == "sed" and any(f.startswith(("-i", "--in-place")) for f in flags)
    if program in WRITERS or in_place:
        return strictest(check_file("write", _clean(a, config), config)
                         for a in _operands(args))
    if program in READERS or program in SEARCHERS:
        for target in _read_targets(program, args):
            if _is_secret(_name(target), config):
                return deny(f"비밀 파일 출력: {target}")
    return None


def _check_git(args):
    i = 0
    while i < len(args) and args[i].startswith("-"):  # global options before the subcommand
        i += 2 if args[i] in ("-C", "-c") else 1
    if i >= len(args):
        return None
    sub, rest = args[i], args[i + 1:]
    short = "".join(a[1:] for a in rest if re.match(r"-[A-Za-z]", a))

    if sub == "push" and ("f" in short or any(
            a.startswith(("--force", "+")) for a in rest)):
        return ask("git push 강제 덮어쓰기")
    if sub == "reset" and "--hard" in rest:
        return ask("git reset --hard (커밋 안 한 변경 삭제)")
    if sub == "clean" and ("f" in short or "--force" in rest) \
            and not ("n" in short or "--dry-run" in rest):
        return ask("git clean -f (추적 안 된 파일 삭제)")
    return None


def _check_delete(program, args, config):
    cmd_style = program in ("rmdir", "rd", "del", "erase")
    targets, recursive = [], False
    for arg in args:
        low = arg.lower()
        if cmd_style and re.fullmatch(r"/[a-z]", low):
            recursive |= low == "/s"
        elif low.startswith("-") and len(low) > 1:
            recursive |= (low == "--recursive"
                          or "-recurse".startswith(low.split(":")[0])
                          or (program == "rm" and bool(re.fullmatch(r"-[a-z]*r[a-z]*", low))
                              and not low.startswith("-fo")))  # PowerShell -Force
        else:
            targets += [t for t in arg.split(",") if t]

    verdicts = []
    for target in targets:
        path = _clean(target, config)
        if recursive and _is_wipe(path, config["home"]):
            verdicts.append(deny(f"드라이브 루트 또는 홈 폴더 삭제: {target}"))
        elif posixpath.basename(path) == ".git":
            verdicts.append(deny("Git 저장소(.git) 삭제"))
        else:
            verdicts.append(check_file("write", path, config))
    if recursive:
        verdicts.append(ask("재귀 삭제"))
    return strictest(verdicts)


def _is_wipe(path, home):
    path = re.sub(r"(/\*|/\.)+$", "", path) or "/"
    if path == "/" or re.fullmatch(r"[a-z]:", path):
        return True
    return path == home or home.startswith(path + "/")  # home itself or a parent of it


def _clean(word, config):
    """Normalize a path taken from a command. Relative paths stay relative ('./x')."""
    home = config["home"]
    p = word.replace("\\", "/")
    p = HOME_VARS.sub(lambda _: home, p)
    if p == "~" or p.startswith("~/"):
        p = home + p[1:]
    p = re.sub(r"^/([a-zA-Z])(?=/|$)", r"\1:", p)
    absolute = p.startswith("/") or re.match(r"[a-zA-Z]:", p)
    p = posixpath.normpath(p).lower()
    return p if absolute else "./" + p


def _name(word):
    return posixpath.basename(word.replace("\\", "/").rstrip("/")).lower()


def _is_secret(name, config):
    if any(fnmatchcase(name, p) for p in config["secret_exempt"]):
        return False
    # "cat .env*" must count too, so also try the name without a trailing wildcard.
    return any(fnmatchcase(n, p) for n in (name, name.rstrip("*"))
               for p in config["secret_patterns"])


def _operands(args):
    return [part for a in args if not a.startswith("-") for part in a.split(",") if part]


def _read_targets(program, args):
    """Arguments that name files a reader or searcher will print."""
    targets, previous = [], ""
    skip_pattern = program in SEARCHERS and not any(
        a.lower() in ("-e", "-pattern") for a in args)
    for arg in args:
        low = arg.lower()
        if low.startswith("-") or (program == "findstr" and low.startswith("/")):
            previous = low
            continue
        if previous in ("-path", "-literalpath"):
            targets += arg.split(",")
        elif previous in ("-e", "-pattern"):
            pass
        elif skip_pattern:
            skip_pattern = False
        else:
            targets += arg.split(",")
        previous = ""
    return targets

"""Confined code (2.48.0): a program an agent runs can read and change only the folders it was given.

    python -I confine.py [--rw PATH]... [--ro PATH]... [--cwd PATH] -- PROGRAM [ARGS...]

Why. run_python and run_command ran with everything the user may do: a script with a wrong path, or a command
written by a small model, could read any file in the home folder and overwrite or delete anything in it. The file
tools were held to the chat's folders (ToolContext.resolve); code was not, and only the question "may I run this?"
stood in front of it. Unattended tasks answer that question themselves.

How. On Linux the kernel does the confining (Landlock, in the kernel since 5.13; no extra program, no root):
this launcher gives up, for itself and for everything it starts, the right to touch any file outside the paths
it is given, then becomes the program. The rule is inherited by every child (a shell, git, pip, another Python),
and nothing the program does can lift it.

  --rw PATH   read, write, create and delete under this folder (the chat's folders, its workspace, the run's
              shared folder, a temporary folder)
  --ro PATH   read and run what is under it, change nothing (the system's own folders, this Python, skills)

Everything else is not there for the program: the rest of the home folder (documents, keys, browser profiles,
other projects), the app's own data (its database, its stored keys), other users' files. The network is left as it
is: agents install packages and fetch data.

What this is not. It fences files and folders. It does not hide the other programs of the user: a confined
program can list them and read how they were started (/proc), on some kernels also the environment they were
started with, and it can talk to anything on the network, services on this computer included. So the app keeps
its own token out of reach (hide_env: the copy of KIMILM_TOKEN that /proc shows is blanked when the engine
starts), and a secret that another program was started with in its environment or on its command line is not
protected by this fence. /tmp is shared with the other programs too.

2.62.0, for macOS and Windows (setting `confine_elsewhere`, off at first):
  macOS     sandbox-exec with a profile: as on Linux, other files of the user cannot be read or changed.
  Windows   the program runs at low integrity: it cannot change anything that is not marked for such programs, and
            only the folders it was given are marked. It can still READ what the user can read: that is said in Settings.

Where Landlock is missing (an old kernel, or the setting above is off) nothing is confined and `available()` says so; the app
then runs code as before and says in Settings that it does. This file imports only the standard library and is
run as a script, so the confined program starts with no code of the app loaded."""
import ctypes
import errno
import os
import struct
import sys

SYS_CREATE_RULESET, SYS_ADD_RULE, SYS_RESTRICT_SELF = 444, 445, 446     # the same numbers on every architecture
PR_SET_NO_NEW_PRIVS = 38
RULE_PATH_BENEATH = 1
CREATE_RULESET_VERSION = 1
# access rights for files and folders (linux/landlock.h)
EXECUTE, WRITE_FILE, READ_FILE, READ_DIR = 1 << 0, 1 << 1, 1 << 2, 1 << 3
REMOVE_DIR, REMOVE_FILE, MAKE_CHAR, MAKE_DIR, MAKE_REG = 1 << 4, 1 << 5, 1 << 6, 1 << 7, 1 << 8
MAKE_SOCK, MAKE_FIFO, MAKE_BLOCK, MAKE_SYM = 1 << 9, 1 << 10, 1 << 11, 1 << 12
REFER, TRUNCATE, IOCTL_DEV = 1 << 13, 1 << 14, 1 << 15                  # since ABI 2, 3 and 5
V1 = (1 << 13) - 1
READ = EXECUTE | READ_FILE | READ_DIR
FILE_RIGHTS = EXECUTE | WRITE_FILE | READ_FILE | TRUNCATE | IOCTL_DEV   # the ones that apply to a single file
# what a program needs to read to run at all: the system's programs, libraries and settings. Not /home, not /root,
# and of /run only where the name servers are written (the rest of /run holds drives that were plugged in, and a
# folder per user with sign-ins of other programs). Not /sysroot or /boot: on an image-based system the home
# folders can be reached through /sysroot by another name.
SYSTEM_RO = ("/usr", "/bin", "/sbin", "/lib", "/lib32", "/lib64", "/libx32", "/etc", "/opt", "/proc", "/sys",
             "/run/systemd/resolve", "/run/NetworkManager", "/run/resolvconf", "/var/lib", "/var/cache", "/snap",
             "/nix")
SYSTEM_RW = ("/dev", "/tmp", "/var/tmp")


def _libc():
    return ctypes.CDLL(None, use_errno=True)


def available():
    """The Landlock version of this kernel, 0 when there is none (another system, an old kernel, switched off)."""
    if not sys.platform.startswith("linux"):
        return 0
    try:
        version = _libc().syscall(SYS_CREATE_RULESET, None, ctypes.c_size_t(0), CREATE_RULESET_VERSION)
    except (OSError, AttributeError):
        return 0
    return int(version) if version and version > 0 else 0


def handled(abi):
    """Every file right this kernel can deny."""
    rights = V1
    if abi >= 2:
        rights |= REFER
    if abi >= 3:
        rights |= TRUNCATE
    if abi >= 5:
        rights |= IOCTL_DEV
    return rights


def _add(libc, ruleset, path, rights):
    try:
        fd = os.open(path, os.O_PATH | os.O_CLOEXEC)
    except OSError:
        return False                              # a path that is not there needs no rule
    try:
        if not os.path.isdir(path):
            rights &= FILE_RIGHTS
        if not rights:
            return False
        rule = struct.pack("=Qi", rights, fd)     # struct landlock_path_beneath_attr (packed)
        if libc.syscall(SYS_ADD_RULE, ruleset, RULE_PATH_BENEATH, rule, 0) != 0:
            raise OSError(ctypes.get_errno(), f"Landlock would not take a rule for {path}")
        return True
    finally:
        os.close(fd)


def restrict(rw=(), ro=(), system=True):
    """Confine this process and everything it starts, from now on. Returns the Landlock version used.
    Raises OSError when the kernel cannot do it (the caller decides whether to go on unconfined)."""
    abi = available()
    if not abi:
        raise OSError(errno.ENOSYS, "this system has no Landlock")
    libc = _libc()
    every = handled(abi)
    # struct landlock_ruleset_attr: handled_access_fs, then (ABI 4) handled_access_net, then (ABI 6) scoped; only
    # files are handled here, so the first field is all that is passed
    attr = struct.pack("=Q", every)
    ruleset = libc.syscall(SYS_CREATE_RULESET, attr, ctypes.c_size_t(len(attr)), 0)
    if ruleset < 0:
        raise OSError(ctypes.get_errno(), "Landlock would not make a rule set")
    try:
        write = every & ~EXECUTE | EXECUTE        # everything inside a folder that was given for writing
        read = READ & every
        if system:
            for path in SYSTEM_RO:
                _add(libc, ruleset, path, read)
            for path in SYSTEM_RW:
                _add(libc, ruleset, path, write)
        for path in ro:
            _add(libc, ruleset, os.path.realpath(path), read)
        for path in rw:
            _add(libc, ruleset, os.path.realpath(path), write)
        if libc.prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) != 0:
            raise OSError(ctypes.get_errno(), "the process could not give up new privileges")
        if libc.syscall(SYS_RESTRICT_SELF, ruleset, 0) != 0:
            raise OSError(ctypes.get_errno(), "Landlock would not confine this process")
    finally:
        os.close(ruleset)
    return abi


def hide_env(name):
    """Blank the value of an environment variable where /proc/<pid>/environ reads it from (Linux). The variable
    stays usable inside this process (os.environ holds its own copy); what another program of the same user reads
    from /proc is a row of x. True when the value is no longer readable there (or never was).

    Why: the engine gets its token in KIMILM_TOKEN and never passes it on to what it starts, but any program of
    the user could read it from /proc/<engine>/environ and then use the engine's API as the app does. That is how
    code confined to a chat's folders would have walked out: with the token it could switch confining off."""
    if not sys.platform.startswith("linux"):
        return False
    key = name.encode() + b"="
    try:
        with open("/proc/self/environ", "rb") as f:
            block = f.read()
        with open("/proc/self/stat", "rb") as f:
            fields = f.read().rsplit(b")", 1)[1].split()
        start, end = int(fields[47]), int(fields[48])          # env_start and env_end (fields 50 and 51)
    except (OSError, IndexError, ValueError):
        return False
    if end - start != len(block):
        return False                                           # not the memory this file was read from: leave it
    at, found = 0, False
    while True:
        i = block.find(key, at)
        if i < 0:
            break
        at = i + len(key)
        if i and block[i - 1:i] != b"\0":
            continue                                           # the end of another variable's name
        stop = block.find(b"\0", at)
        stop = len(block) if stop < 0 else stop
        if stop > at:
            ctypes.memset(start + at, ord("x"), stop - at)
            found = True
    if not found:
        return True
    try:
        with open("/proc/self/environ", "rb") as f:
            after = f.read()
    except OSError:
        return False
    return after != block


def kind():
    """How this computer can hold a program to its folders: "landlock" | "seatbelt" | "integrity" | ""."""
    if sys.platform.startswith("linux"):
        return "landlock" if available() else ""
    if sys.platform == "darwin":
        return "seatbelt" if os.path.exists("/usr/bin/sandbox-exec") else ""
    return "integrity" if sys.platform == "win32" else ""


# ------------------------------------------------------------------------------------------------------- macOS
def seatbelt(rw, ro):
    """The profile for sandbox-exec: everything allowed but the user's files, except the folders given."""
    quote = lambda p: '"' + os.path.realpath(p).replace("\\", "\\\\").replace('"', '\\"') + '"'      # noqa: E731
    under = lambda paths: " ".join(f"(subpath {quote(p)})" for p in dict.fromkeys(paths))                # noqa: E731
    return "\n".join([
        "(version 1)", "(allow default)",
        "(deny file-write*)",
        f'(allow file-write* {under(rw)} (subpath "/dev") (subpath "/private/tmp") (subpath "/private/var/folders"))',
        '(deny file-read-data (subpath "/Users") (subpath "/Volumes") (subpath "/private/var/root"))',
        f"(allow file-read-data {under([*rw, *ro])})"])


# ----------------------------------------------------------------------------------------------------- Windows
def run_low(program, rw, cwd):
    """Run the program at low integrity and wait for it; its exit code. Windows refuses such a program every change to a file, a folder or a
    registry key that does not carry the "low" label; the folders given get it (it stays: such programs, and nothing else,
    may then write there, which is what was asked for)."""
    from ctypes import wintypes as w
    adv, k32 = ctypes.WinDLL("advapi32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)

    def must(ok, what):
        if not ok:
            raise ctypes.WinError(ctypes.get_last_error(), what)
        return ok
    P = ctypes.c_void_p
    k32.GetCurrentProcess.restype = w.HANDLE
    k32.LocalFree.argtypes = [P]
    adv.OpenProcessToken.argtypes = [w.HANDLE, w.DWORD, ctypes.POINTER(w.HANDLE)]
    adv.DuplicateTokenEx.argtypes = [w.HANDLE, w.DWORD, P, ctypes.c_int, ctypes.c_int, ctypes.POINTER(w.HANDLE)]
    adv.ConvertStringSidToSidW.argtypes = [w.LPCWSTR, ctypes.POINTER(P)]
    adv.GetLengthSid.argtypes = [P]
    adv.SetTokenInformation.argtypes = [w.HANDLE, ctypes.c_int, P, w.DWORD]
    adv.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = [w.LPCWSTR, w.DWORD, ctypes.POINTER(P), P]
    adv.GetSecurityDescriptorSacl.argtypes = [P, ctypes.POINTER(w.BOOL), ctypes.POINTER(P), ctypes.POINTER(w.BOOL)]
    adv.SetNamedSecurityInfoW.argtypes = [w.LPWSTR, ctypes.c_int, w.DWORD, P, P, P, P]
    adv.GetNamedSecurityInfoW.argtypes = [w.LPCWSTR, ctypes.c_int, w.DWORD, P, P, P, ctypes.POINTER(P), ctypes.POINTER(P)]
    adv.ConvertSecurityDescriptorToStringSecurityDescriptorW.argtypes = [P, w.DWORD, w.DWORD, ctypes.POINTER(w.LPWSTR), P]
    LABEL = 0x10                                            # LABEL_SECURITY_INFORMATION
    sd = P()
    must(adv.ConvertStringSecurityDescriptorToSecurityDescriptorW("S:(ML;OICI;NW;;;LW)", 1, ctypes.byref(sd), None), "the label")
    there, sacl, by_default = w.BOOL(), P(), w.BOOL()
    must(adv.GetSecurityDescriptorSacl(sd, ctypes.byref(there), ctypes.byref(sacl), ctypes.byref(by_default)), "the label")
    for path in dict.fromkeys(os.path.realpath(p) for p in rw):
        if not os.path.exists(path):
            continue
        have, old, text = P(), P(), w.LPWSTR()
        if adv.GetNamedSecurityInfoW(path, 1, LABEL, None, None, None, ctypes.byref(old), ctypes.byref(have)) == 0:
            if adv.ConvertSecurityDescriptorToStringSecurityDescriptorW(have, 1, LABEL, ctypes.byref(text), None) and "OICI" in (text.value or "") and ";LW)" in text.value:
                continue                                    # marked before: marking a big folder again takes long
        code = adv.SetNamedSecurityInfoW(path, 1, LABEL, None, None, None, sacl)
        if code:
            raise OSError(code, f"{path} could not be opened to the program (error {code})")
    token, low, sid = w.HANDLE(), w.HANDLE(), P()
    must(adv.OpenProcessToken(k32.GetCurrentProcess(), 0x02000000, ctypes.byref(token)), "the token")
    must(adv.DuplicateTokenEx(token, 0x02000000, None, 2, 1, ctypes.byref(low)), "the token")
    must(adv.ConvertStringSidToSidW("S-1-16-4096", ctypes.byref(sid)), "the level")

    class Label(ctypes.Structure):
        _fields_ = [("sid", P), ("attributes", w.DWORD)]
    label = Label(sid, 0x20)                                # SE_GROUP_INTEGRITY
    must(adv.SetTokenInformation(low, 25, ctypes.byref(label), ctypes.sizeof(label) + adv.GetLengthSid(sid)), "the level")

    class Start(ctypes.Structure):
        _fields_ = [("cb", w.DWORD), ("r1", w.LPWSTR), ("desktop", w.LPWSTR), ("title", w.LPWSTR), *[(n, w.DWORD) for n in "x y xs ys xc yc fill flags".split()],
                    ("show", w.WORD), ("r2", w.WORD), ("r3", P), ("i", w.HANDLE), ("o", w.HANDLE), ("e", w.HANDLE)]

    class Made(ctypes.Structure):
        _fields_ = [("process", w.HANDLE), ("thread", w.HANDLE), ("pid", w.DWORD), ("tid", w.DWORD)]
    k32.GetStdHandle.restype, k32.GetStdHandle.argtypes = w.HANDLE, [w.DWORD]
    k32.SetHandleInformation.argtypes = [w.HANDLE, w.DWORD, w.DWORD]
    start, made = Start(), Made()
    start.cb, start.flags = ctypes.sizeof(start), 0x100     # STARTF_USESTDHANDLES
    for field, n in (("i", -10), ("o", -11), ("e", -12)):
        h = k32.GetStdHandle(w.DWORD(n & 0xFFFFFFFF))
        if h:
            k32.SetHandleInformation(h, 1, 1)
        setattr(start, field, h)
    import subprocess
    line = ctypes.create_unicode_buffer(subprocess.list2cmdline(program))
    adv.CreateProcessAsUserW.argtypes = [w.HANDLE, w.LPCWSTR, w.LPWSTR, P, P, w.BOOL, w.DWORD, P, w.LPCWSTR, P, P]
    must(adv.CreateProcessAsUserW(low, None, line, None, None, True, 0x08000000, None, cwd, ctypes.byref(start), ctypes.byref(made)), f"starting {program[0]}")
    k32.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]
    k32.GetExitCodeProcess.argtypes = [w.HANDLE, ctypes.POINTER(w.DWORD)]
    k32.WaitForSingleObject(made.process, 0xFFFFFFFF)
    code = w.DWORD()
    k32.GetExitCodeProcess(made.process, ctypes.byref(code))
    return ctypes.c_int32(code.value).value


def command(program, rw=(), ro=(), cwd=None, python=None):
    """The command line that runs `program` (a list) confined: this file as a script of the app's own Python."""
    argv = [python or sys.executable, "-I", os.path.abspath(__file__)]
    for path in dict.fromkeys(str(p) for p in rw if p):
        argv += ["--rw", path]
    for path in dict.fromkeys(str(p) for p in ro if p):
        argv += ["--ro", path]
    if cwd:
        argv += ["--cwd", str(cwd)]
    return argv + ["--", *[str(a) for a in program]]


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    rw, ro, cwd = [], [], None
    while args and args[0] != "--":
        flag = args.pop(0)
        if flag in ("--rw", "--ro", "--cwd") and args:
            value = args.pop(0)
            if flag == "--rw":
                rw.append(value)
            elif flag == "--ro":
                ro.append(value)
            else:
                cwd = value
        else:
            print(f"confine: unknown argument {flag!r}", file=sys.stderr)
            return 2
    program = args[1:]
    if not program:
        print("usage: confine.py [--rw PATH]... [--ro PATH]... [--cwd PATH] -- PROGRAM [ARGS...]", file=sys.stderr)
        return 2
    try:
        if kind() == "integrity":
            return run_low(program, rw, cwd)
        if kind() == "seatbelt":
            program = ["/usr/bin/sandbox-exec", "-p", seatbelt(rw, ro), *program]
        else:
            restrict(rw, ro)
    except OSError as exc:
        # never run unconfined what was asked to run confined
        print(f"confine: could not confine the program ({exc}); it was not run", file=sys.stderr)
        return 126
    if cwd:
        try:
            os.chdir(cwd)
        except OSError as exc:
            print(f"confine: {cwd}: {exc}", file=sys.stderr)
            return 126
    try:
        os.execvp(program[0], program)
    except OSError as exc:
        print(f"confine: could not start {program[0]}: {exc}", file=sys.stderr)
        return 127


if __name__ == "__main__":
    sys.exit(main())

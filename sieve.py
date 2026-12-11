#!/usr/bin/env python3

import argparse, json, os, random, re, shutil, socket, string, sys, threading, time
import ipaddress
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

try:
    import ssl
except Exception:
    ssl = None

try:
    import requests
    import dns.resolver, dns.query, dns.zone, dns.exception, dns.rdatatype
except ImportError as Missing:
    print("missing dependency:", Missing)
    print("fix:  pip install -r requirements.txt")
    sys.exit(1)

Version = "0.4.0"

Banner = r"""
 ▄▄▄▄▀▀▀▀▀▄     ▄▄▀▒  ▄▄▄▄▀▀▀▀▀▄     ▄▄▄▄    ▄     ▄▄▄▄▀▀▀▀▀▄
▄▀████▄▄███    ▄▀██░ ▄▀████▄▄██▀▀▄  ▄▀██▒    ░▀▄  ▄▀████▄▄██▀▀▄
▓███▓▀▀▀▄▄▄▄▄  ▓████ ▓███▄▄▀▀▄▄███  ▓███░    ▒██▄ ▓███▄▄▀▀▄▄███
▀▀▀▀▀▄▄▄▄▓▓▓▀▀ ▒▓▓▓░ ▒▓▓▓▀▀▀█ ▀▀▀▀  ▒▓▓▓░    ▓▓▓▒ ▒▓▓▓▀▀▀█ ▀▀▀▀
░▀▀▀░   ▀▄▄▒▒▒ ░▒▒▒▒ ░▒▒▒▒▄▀▀ ▄▄▄▄▄ ░▒▒▒▀▀▄ ▄░▒▒▓ ░▒▒▒▒▄▀▀ ▄▄▄▄▄
▀▄▄░ ▀▀▀▄▀▄░░▓ █░░░▓ ▄▄░░░▀▀▄▀▀░▒▓▒ ▀▄▄░ ▒▀▀▀░░▄▀ ▄▄░░░▀▀▄▀▀░▒▓▒
  ▀▀▄▄▄▄▄▄▄▄▀  █▄▄▄█  ▀▄▄▄▄▄▄▄▄▄▄▀    ▀▀▄▄▄▄▄▄▀    ▀▄▄▄▄▄▄▄▄▄▄▀
"""

AsciiBanner = r"""
 ____  _   _ ____  ____  _____ ____ ___  _   _
/ ___|| | | | __ )|  _ \| ____/ ___/ _ \| \ | |
\___ \| | | |  _ \| |_) |  _|| |  | | | |  \| |
 ___) | |_| | |_) |  _ <| |__| |__| |_| | |\  |
|____/ \___/|____/|_| \_\_____\____\___/|_| \_|
"""

Wordlist = """
www mail webmail smtp pop imap vpn remote dev staging stage test qa uat sandbox
demo beta alpha api gateway graphql internal intranet admin portal dashboard
panel cpanel whm ns1 ns2 dns dns1 dns2 mx mx1 mx2 ftp sftp ssh git gitlab svn
jira confluence wiki docs help support status monitor monitoring grafana
prometheus kibana elastic logs sentry backup old new legacy v1 v2 cdn static
assets img images media files upload uploads download store shop cart pay
payment payments billing crm erp hr auth login sso oauth id accounts account
signup app apps mobile m blog news press go link edge proxy lb cache redis db
database mysql postgres mongo sql ldap ad exchange owa autodiscover meet video
chat relay mailer newsletter track analytics ads affiliate partner partners
vendor corp office lab labs eng build ci jenkins airflow kafka queue jobs cron
worker node cluster k8s kube docker registry vault secrets audit security soc
nagios zabbix puppet chef ansible terraform consul search solr report reports
bi data warehouse etl spark tableau metabase superset ml ai model gpu
""".split()

EnvTokens = ["prod", "production", "staging", "stage", "stg", "dev", "development",
             "test", "testing", "qa", "uat", "sandbox", "beta", "alpha", "preprod",
             "preview", "v1", "v2", "v3", "old", "new", "legacy"]

TakeoverSuffixes = [
    ("github.io", "GitHub Pages"), ("herokuapp.com", "Heroku"),
    ("s3.amazonaws.com", "AWS S3"), ("azurewebsites.net", "Azure App Service"),
    ("cloudapp.net", "Azure Cloud App"), ("readme.io", "ReadMe"),
    ("ngrok.io", "ngrok"), ("netlify.app", "Netlify"), ("vercel.app", "Vercel"),
    ("surge.sh", "Surge"), ("bitbucket.io", "Bitbucket"), ("ghost.io", "Ghost"),
    ("tumblr.com", "Tumblr"), ("wordpress.com", "WordPress"),
    ("myshopify.com", "Shopify"), ("zendesk.com", "Zendesk"),
    ("pantheonsite.io", "Pantheon"), ("fly.dev", "Fly.io"),
    ("onrender.com", "Render"), ("web.app", "Firebase"),
    ("firebaseapp.com", "Firebase"), ("readthedocs.io", "ReadTheDocs"),
    ("cargo.site", "Cargo"), ("strikingly.com", "Strikingly"),
]
TakeoverContains = [("s3-website", "AWS S3 Website"), ("elasticbeanstalk.com", "AWS Elastic Beanstalk")]

SoftwareSigs = [
    ("Jellyfin", "media server", ["jellyfin"], [], ["jellyfin"]),
    ("UniFi Network", "network controller", ["unifi"], [], ["unifi network", "ubiquiti"]),
    ("Wazuh", "SIEM dashboard", ["wazuh"], [], ["wazuh"]),
    ("LibreNMS", "network monitoring", ["librenms"], [], ["librenms"]),
    ("Grafana", "metrics dashboard", ["grafana"], [], ["grafana"]),
    ("pfSense/OPNsense", "firewall", ["pfsense", "opnsense"], [], ["pfsense", "opnsense"]),
    ("phpMyAdmin", "database admin", ["phpmyadmin"], [], ["phpmyadmin"]),
    ("Zabbix", "monitoring", ["zabbix"], [], ["zabbix"]),
    ("Portainer", "container admin", ["portainer"], [], ["portainer"]),
    ("Proxmox", "virtualization", ["proxmox"], [], ["proxmox"]),
    ("cPanel/WHM", "hosting panel", ["cpanel", "whm"], ["cpsrvd"], ["cpanel"]),
    ("Nextcloud", "file sync", ["nextcloud"], [], ["nextcloud"]),
    ("GitLab", "code/devops", ["gitlab"], [], ["gitlab"]),
    ("Jenkins", "CI server", ["jenkins"], ["jenkins"], ["jenkins"]),
    ("Keycloak", "identity/SSO", ["keycloak"], [], ["keycloak"]),
]

CdnServerTokens = ["cloudflare", "akamai", "fastly", "cloudfront", "sucuri", "incapsula",
                   "stackpath", "bunnycdn", "keycdn", "cachefly", "g-core", "azureedge", "edgecast"]

AuthPayTokens = ["sso", "auth", "login", "signin", "pay", "payment", "billing",
                 "checkout", "identity", "oauth", "wallet", "fee"]

NameRe = re.compile(
    r"^(?=.{1,253}$)(?:[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9_])?\.)+"
    r"[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9_])?$")


class Cfg:
    Color = True
    Ascii = False
    Verbose = 1
    Timeout = 25
    Threads = 6
    DnsThreads = 16
    Rate = 1.0


class Pal:
    Reset = "\033[0m"; Bold = "\033[1m"; Dim = "\033[2m"; Ital = "\033[3m"
    Red = "\033[38;5;203m"; Green = "\033[38;5;84m"; Yellow = "\033[38;5;221m"
    Blue = "\033[38;5;75m"; Cyan = "\033[38;5;87m"; Mag = "\033[38;5;177m"
    Pink = "\033[38;5;211m"; Orange = "\033[38;5;215m"; Grey = "\033[38;5;245m"
    White = "\033[38;5;255m"
    GradLine = ["\033[38;5;51m", "\033[38;5;45m", "\033[38;5;39m", "\033[38;5;75m",
                "\033[38;5;69m", "\033[38;5;105m", "\033[38;5;141m", "\033[38;5;177m",
                "\033[38;5;213m"]


IoLock = threading.Lock()


class Prog:

    Active = False
    Line = ""
    Last = 0.0

    @classmethod
    def Clear(cls):
        if cls.Active and sys.stdout.isatty():
            with IoLock:
                sys.stdout.write("\r" + " " * (len(cls.Line) + 2) + "\r")
                sys.stdout.flush()

    @classmethod
    def Set(cls, Text, Force=False):
        if not sys.stdout.isatty():
            return
        Now = time.monotonic()
        if not Force and Now - cls.Last < 0.2:
            return
        cls.Last = Now
        Line = " " + Stamp() + " " + Paint(Text, Pal.Grey)
        with IoLock:
            sys.stdout.write("\r" + Line + "   ")
            sys.stdout.flush()
        cls.Line = " " + Stamp() + " " + Text
        cls.Active = True

    @classmethod
    def Done(cls):
        cls.Clear()
        cls.Active = False
        cls.Line = ""


def IsAscii(S):
    try:
        S.encode("ascii"); return True
    except Exception:
        return False


def Glyph(U, A):
    return A if Cfg.Ascii else U


def Paint(Text, Code):
    if not Cfg.Color:
        return Text
    return f"{Code}{Text}{Pal.Reset}"


def Stamp():
    return Paint(datetime.now().strftime("%H:%M:%S"), Pal.Grey)


def Emit(Tag, TagColor, Msg, Level=1):
    if Cfg.Verbose < Level:
        return
    Prog.Clear()
    Bracket = Paint("[", Pal.Grey) + Paint(Tag, TagColor) + Paint("]", Pal.Grey)
    with IoLock:
        sys.stdout.write(f" {Stamp()} {Bracket} {Msg}\n")
        sys.stdout.flush()


def Info(Msg, Level=1): Emit("*", Pal.Blue, Msg, Level)
def Good(Msg, Level=1): Emit("+", Pal.Green, Paint(Msg, Pal.Green), Level)
def Warn(Msg, Level=1): Emit("!", Pal.Yellow, Paint(Msg, Pal.Yellow), Level)
def Fail(Msg, Level=1): Emit("x", Pal.Red, Paint(Msg, Pal.Red), Level)
def Step(Msg, Level=1): Emit(">", Pal.Mag, Paint(Msg, Pal.Mag + Pal.Bold), Level)
def Alert(Msg, Level=1): Emit("!!", Pal.Bold + Pal.Red, Paint(Msg, Pal.Bold + Pal.Red), Level)


def Hit(Msg, Level=1):
    if Cfg.Verbose < Level:
        return
    Prog.Clear()
    Flag = Paint("HIT", Pal.Bold + Pal.Green)
    Bracket = Paint("[", Pal.Grey) + Flag + Paint("]", Pal.Grey)
    with IoLock:
        sys.stdout.write(f" {Stamp()} {Bracket} {Paint(Msg, Pal.White)}\n")
        sys.stdout.flush()


def Sub(Msg, Level=2):
    if Cfg.Verbose < Level:
        return
    Prog.Clear()
    Branch = "-" if Cfg.Ascii else "└─"
    with IoLock:
        sys.stdout.write(f"          {Paint(Branch, Pal.Grey)} {Paint(Msg, Pal.Grey)}\n")
        sys.stdout.flush()


def Hdr(Title):
    if Cfg.Verbose < 1:
        return
    Prog.Clear()
    if Cfg.Ascii:
        Bar = "-" * (len(Title) + 6)
        print(); print(Paint(f"+{Bar}+", Pal.Blue))
        print(Paint("|", Pal.Blue) + Paint(f"   {Title}   ", Pal.Bold + Pal.Cyan) + Paint("|", Pal.Blue))
        print(Paint(f"+{Bar}+", Pal.Blue))
        return
    Bar = "━" * (len(Title) + 6)
    print(); print(Paint(f"┏{Bar}┓", Pal.Blue))
    print(Paint("┃", Pal.Blue) + Paint(f"   {Title}   ", Pal.Bold + Pal.Cyan) + Paint("┃", Pal.Blue))
    print(Paint(f"┗{Bar}┛", Pal.Blue))


def ReconfigureStdio():
    try:
        sys.stdout.reconfigure(errors="replace")
        sys.stderr.reconfigure(errors="replace")
        return
    except Exception:
        pass
    try:
        import io
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")
    except Exception:
        pass


def EnableAnsi():
    if os.name != "nt":
        return
    try:
        import ctypes
        K = ctypes.windll.kernel32
        H = K.GetStdHandle(-11)
        Mode = ctypes.c_uint32()
        if K.GetConsoleMode(H, ctypes.byref(Mode)):
            K.SetConsoleMode(H, Mode.value | 0x0004)
    except Exception:
        pass


def ShowBanner():
    if Cfg.Verbose < 1:
        return
    Src = AsciiBanner if Cfg.Ascii else Banner
    Out = []; Idx = 0
    for Ln in Src.split("\n"):
        if Ln.strip() == "":
            Out.append(Ln); continue
        Color = Pal.GradLine[Idx % len(Pal.GradLine)] if Cfg.Color else ""
        Reset = Pal.Reset if Cfg.Color else ""
        Out.append(f"{Color}{Ln}{Reset}")
        Idx += 1
    print("\n".join(Out))
    Tag = Paint("scope-locked subdomain recon + triage", Pal.Grey + Pal.Ital)
    Ver = Paint(f"v{Version}", Pal.Cyan)
    Dot = Glyph("·", "-")
    print(f"      {Ver}  {Tag}  {Paint(Dot, Pal.Grey)} {Paint('no keys ' + Dot + ' no database ' + Dot + ' passive by default', Pal.Grey)}\n")


def Prompt(Question, Default=None, Choices=None):
    Suffix = ""
    if Choices:
        Suffix = Paint(f" [{'/'.join(Choices)}]", Pal.Grey)
    if Default:
        Suffix += Paint(f" ({Default})", Pal.Grey)
    Caret = Glyph("›", ">")
    while True:
        try:
            Ans = input(f" {Paint('?', Pal.Pink)} {Paint(Question, Pal.White)}{Suffix} {Paint(Caret, Pal.Pink)} ").strip()
        except (EOFError, KeyboardInterrupt):
            print(); raise KeyboardInterrupt
        if not Ans and Default is not None:
            return Default
        if Choices and Ans not in Choices:
            Fail(f"pick one of: {', '.join(Choices)}"); continue
        if Ans:
            return Ans


def PromptInt(Question, Default, Min, Max):
    while True:
        Ans = Prompt(Question, Default=str(Default))
        try:
            Val = int(Ans)
        except ValueError:
            Fail(f"enter a whole number between {Min} and {Max}"); continue
        if Min <= Val <= Max:
            return Val
        Fail(f"enter a whole number between {Min} and {Max}")


class Ctl:
    Stop = threading.Event()


class ScanAbort(Exception):
    def __init__(self, Save):
        super().__init__("scan aborted")
        self.Save = Save


def InterruptMenu(Label):
    print()
    Warn(f"paused during: {Label}")
    if not sys.stdin.isatty():
        return "s"
    print(f"   {Paint('c', Pal.Cyan)}  continue scan        {Paint('k', Pal.Cyan)}  skip this phase")
    print(f"   {Paint('s', Pal.Cyan)}  save partial & quit  {Paint('q', Pal.Cyan)}  quit without saving")
    try:
        return Prompt("choice", Default="s", Choices=["c", "k", "s", "q"])
    except KeyboardInterrupt:
        print(); return "q"


def Phase(Label, Fn):
    while True:
        try:
            return Fn()
        except KeyboardInterrupt:
            Ctl.Stop.set()
            Act = InterruptMenu(Label)
            if Act == "c":
                Ctl.Stop.clear(); Info(f"resuming {Label}"); continue
            if Act == "k":
                Ctl.Stop.clear(); Warn(f"skipped {Label}"); return None
            raise ScanAbort(Save=(Act == "s"))


def RunPool(Fn, Items, Workers, OnResult=None, Label=None, StatFn=None):
    Out = []
    Items = list(Items)
    if not Items:
        return Out
    Total = len(Items); Done = 0
    Milestone = max(1, Total // 4)
    Ex = ThreadPoolExecutor(max_workers=max(1, min(Workers, Total)))
    try:
        FutMap = {Ex.submit(Fn, It): It for It in Items}
        for F in as_completed(FutMap):
            if Ctl.Stop.is_set():
                break
            It = FutMap[F]
            try:
                R = F.result()
            except Exception:
                R = None
            Out.append((It, R))
            if OnResult:
                OnResult(It, R)
            Done += 1
            if Label:
                Extra = (" · " + StatFn()) if StatFn else ""
                if sys.stdout.isatty():
                    Prog.Set(f"{Label} {Done}/{Total}{Extra}")
                elif Done % Milestone == 0 or Done == Total:
                    Info(f"{Label} {Done}/{Total}{Extra}")
    except KeyboardInterrupt:
        Ctl.Stop.set(); raise
    finally:
        try:
            Ex.shutdown(wait=False, cancel_futures=True)
        except TypeError:
            Ex.shutdown(wait=False)
        Prog.Done()
    return Out


def NowIso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def Die(Msg):
    Fail(Msg); sys.exit(2)


def NormalizeHost(Raw):
    if not Raw:
        return None
    N = str(Raw).strip().lower().rstrip(".")
    if not N or any(C in N for C in " /\\@:*?\"<>|,"):
        return None
    try:
        ipaddress.ip_address(N)
        return None
    except ValueError:
        pass
    try:
        N = ".".join(L if IsAscii(L) else L.encode("idna").decode("ascii") for L in N.split("."))
    except Exception:
        return None
    return N if NameRe.match(N) else None


def HostFromInput(T):
    T = T.strip()
    if "://" in T:
        T = urlsplit(T).hostname or ""
    else:
        T = re.split(r"[/?#]", T)[0]
        if T.count(":") == 1:
            H, _, P = T.partition(":")
            if P.isdigit():
                T = H
    return NormalizeHost(T)


def CleanName(Raw):
    if not Raw:
        return None
    N = str(Raw).strip().lower().rstrip(".")
    if N.startswith("*."):
        N = N[2:]
    return NormalizeHost(N)


def ParseRule(Token):
    if Token.startswith("="):
        return NormalizeHost(Token[1:]), "exact"
    if Token.startswith("*."):
        return NormalizeHost(Token[2:]), "sub"
    return NormalizeHost(Token), "tree"


def RuleMatch(Host, Base, Mode):
    if not Base:
        return False
    if Mode == "exact":
        return Host == Base
    if Mode == "sub":
        return Host.endswith("." + Base)
    return Host == Base or Host.endswith("." + Base)


def RulesMatcher(Rules):
    Inc, Exc = [], []
    for Line in Rules:
        Line = Line.split("#", 1)[0].strip().lower().rstrip(".")
        if not Line:
            continue
        Neg = Line.startswith("!")
        Base, Mode = ParseRule(Line[1:] if Neg else Line)
        if Base is None:
            continue
        (Exc if Neg else Inc).append((Base, Mode))
    def Match(Host):
        H = NormalizeHost(Host)
        if not H:
            return False
        for B, M in Exc:
            if RuleMatch(H, B, M):
                return False
        for B, M in Inc:
            if RuleMatch(H, B, M):
                return True
        return False
    return Match


def ScopedHosts(State_):
    Rules = State_.get("Scope", {}).get("Rules", [])
    if not Rules:
        return dict(State_["Hosts"])
    Match = RulesMatcher(Rules)
    return {N: H for N, H in State_["Hosts"].items() if Match(N)}


class Scope:
    def __init__(self, ScopePath):
        self.Include, self.Exclude, self.RawRules = [], [], []
        for Line in Path(ScopePath).read_text(encoding="utf-8").splitlines():
            Line = Line.split("#", 1)[0].strip().lower().rstrip(".")
            if not Line:
                continue
            self.RawRules.append(Line)
            Neg = Line.startswith("!")
            Base, Mode = ParseRule(Line[1:] if Neg else Line)
            if Base is None:
                raise ValueError(f"bad scope rule: {Line}")
            (self.Exclude if Neg else self.Include).append((Base, Mode))
        if not self.Include:
            raise ValueError("scope file has no include rules")
        self.AllBases = sorted({B for B, M in self.Include})
        Trees = [B for B, M in self.Include if M == "tree"]
        self.QueryZones = [B for B in self.AllBases
                           if not any(B != T and B.endswith("." + T) for T in Trees)]
        self.ZoneCuts = list(dict.fromkeys(B for B, M in self.Include if M in ("tree", "sub")))

    def Match(self, Host):
        H = NormalizeHost(Host)
        if not H:
            return False
        for Base, Mode in self.Exclude:
            if RuleMatch(H, Base, Mode):
                return False
        for Base, Mode in self.Include:
            if RuleMatch(H, Base, Mode):
                return True
        return False


def TouchPrivate(PathStr):
    P = Path(PathStr)
    P.parent.mkdir(parents=True, exist_ok=True)
    Fd = os.open(str(P), os.O_CREAT | os.O_WRONLY | os.O_APPEND, 0o600)
    os.close(Fd)
    try:
        os.chmod(str(P), 0o600)
    except OSError:
        pass


class Audit:
    def __init__(self, FilePath):
        self.FilePath = FilePath
        self.Lock = threading.Lock()
        TouchPrivate(FilePath)

    def Write(self, Kind, Target, **Extra):
        Row = {"Ts": NowIso(), "Kind": Kind, "Target": Target}
        Row.update(Extra)
        with self.Lock:
            with open(self.FilePath, "a", encoding="utf-8") as F:
                F.write(json.dumps(Row, ensure_ascii=False) + "\n")


class NullAudit:
    def Write(self, *A, **K):
        pass


class Http:
    UserAgent = f"subrecon/{Version} (authorized scope-locked research)"

    def __init__(self, Audit_, MinInterval=None, Timeout=None):
        self.Audit = Audit_
        self.MinInterval = MinInterval if MinInterval is not None else Cfg.Rate
        self.Timeout = Timeout or Cfg.Timeout
        self.LastHit, self.Lock = {}, threading.Lock()
        self.Local = threading.local()

    def _Session(self):
        S = getattr(self.Local, "S", None)
        if S is None:
            S = requests.Session()
            S.headers["User-Agent"] = self.UserAgent
            self.Local.S = S
        return S

    def _Throttle(self, Host):
        while True:
            with self.Lock:
                Now = time.monotonic()
                Due = self.LastHit.get(Host, 0.0) + self.MinInterval
                if Now >= Due:
                    self.LastHit[Host] = Now
                    return
                Wait = Due - Now
            time.sleep(min(Wait, 0.5))

    def Get(self, Url, Params=None, Timeout=None):
        Host = urlsplit(Url).netloc
        for Attempt in range(3):
            self._Throttle(Host)
            try:
                Resp = self._Session().get(Url, params=Params, timeout=Timeout or self.Timeout)
            except requests.RequestException as Err:
                self.Audit.Write("http", Url, Params=Params, Error=str(Err)[:200])
                return None
            self.Audit.Write("http", Url, Params=Params,
                             Status=Resp.status_code, Bytes=len(Resp.content))
            if Resp.status_code in (429, 503) and Attempt < 2:
                try:
                    Wait = int(Resp.headers.get("Retry-After", "0"))
                except ValueError:
                    Wait = 0
                time.sleep(min(max(Wait, 2 ** (Attempt + 1)), 30))
                continue
            return Resp
        return None

    def Probe(self, Host):
        self._Throttle(Host)
        for Scheme, Port in (("https", 443), ("http", 80)):
            if Scheme == "https" and ssl is None:
                continue
            Res = self._ProbeOnce(Host, Scheme, Port)
            if Res.get("Ok"):
                self.Audit.Write("http", f"{Scheme}://{Host}/", Phase="enrich",
                                 Status=Res["Status"], Bytes=Res.get("BodyLen", 0))
                return Res
        self.Audit.Write("http", Host, Phase="enrich", Result="no-service")
        return {"Ok": False, "Status": 0, "Title": "", "Server": "", "Location": "",
                "Tls": None, "Scheme": "", "BodyLen": 0, "Body": b""}

    def _ProbeOnce(self, Host, Scheme, Port):
        Out = {"Ok": False, "Status": 0, "Title": "", "Server": "", "Location": "",
               "Tls": None, "Scheme": Scheme, "BodyLen": 0, "Body": b""}
        try:
            Sock = socket.create_connection((Host, Port), timeout=4)
        except Exception:
            return Out
        Sock.settimeout(4)
        try:
            if Scheme == "https":
                Ctx = ssl.create_default_context()
                Ctx.check_hostname = False
                Ctx.verify_mode = ssl.CERT_NONE
                Sock = Ctx.wrap_socket(Sock, server_hostname=Host)
                try:
                    Der = Sock.getpeercert(binary_form=True)
                    if Der:
                        Out["Tls"] = ParseCertCnSan(Der)
                except Exception:
                    pass
            Req = (f"GET / HTTP/1.0\r\nHost: {Host}\r\nUser-Agent: {self.UserAgent}\r\n"
                   f"Accept: */*\r\nAccept-Encoding: identity\r\nConnection: close\r\n\r\n")
            Sock.sendall(Req.encode())
            Buf = b""
            while len(Buf) < 131072:
                try:
                    Chunk = Sock.recv(65536)
                except socket.timeout:
                    break
                if not Chunk:
                    break
                Buf += Chunk
        except Exception:
            try:
                Sock.close()
            except Exception:
                pass
            return Out
        try:
            Sock.close()
        except Exception:
            pass
        Sep = Buf.find(b"\r\n\r\n")
        if Sep == -1:
            return Out
        Head = Buf[:Sep].decode("iso-8859-1", "ignore")
        Body = Buf[Sep + 4:]
        Lines = Head.split("\r\n")
        M = re.search(r"\s(\d{3})", Lines[0] + " ")
        if M:
            Out["Status"] = int(M.group(1))
        for Ln in Lines[1:]:
            if ":" in Ln:
                K, _, V = Ln.partition(":")
                K = K.strip().lower(); V = V.strip()
                if K == "server":
                    Out["Server"] = V
                elif K == "location":
                    Out["Location"] = V
        Out["Title"] = ExtractTitle(Body)
        Out["BodyLen"] = len(Buf)
        Out["Body"] = Body[:65536]
        Out["Ok"] = Out["Status"] > 0
        return Out


def ExtractTitle(Body):
    if not Body:
        return ""
    M = re.search(rb"<title[^>]*>(.*?)</title>", Body, re.I | re.S)
    if not M:
        return ""
    Txt = re.sub(rb"\s+", b" ", M.group(1)).strip()
    return Txt.decode("utf-8", "ignore")[:160]


def DerTLV(Data, Pos):
    Tag = Data[Pos]; Pos += 1
    L = Data[Pos]; Pos += 1
    if L & 0x80:
        N = L & 0x7F
        L = int.from_bytes(Data[Pos:Pos + N], "big"); Pos += N
    return Tag, Pos, Data[Pos:Pos + L], Pos + L


def DerKids(Blob):
    Out = []; Pos = 0
    while Pos < len(Blob):
        Tag, Start, Val, Pos = DerTLV(Blob, Pos)
        Out.append((Tag, Val))
    return Out


def ParseCertCnSan(Der):
    Out = {"Cn": "", "Sans": [], "Issuer": "", "NotAfter": ""}
    try:
        _, _, Cert, _ = DerTLV(Der, 0)
        Fields = DerKids(DerKids(Cert)[0][1])
        I = 1 if Fields and Fields[0][0] == 0xA0 else 0
        Issuer = Fields[I + 2][1]; Validity = Fields[I + 3][1]; Subject = Fields[I + 4][1]

        def CnO(Name):
            Cn = ""; O = ""
            for _, Rdn in DerKids(Name):
                for _, Atv in DerKids(Rdn):
                    Kv = DerKids(Atv)
                    if len(Kv) >= 2:
                        Raw = Kv[0][1]; Val = Kv[1][1].decode("utf-8", "ignore")
                        if Raw == b"\x55\x04\x03":
                            Cn = Val
                        elif Raw == b"\x55\x04\x0a":
                            O = Val
            return Cn, O

        Out["Cn"] = CnO(Subject)[0]
        ICn, IO = CnO(Issuer)
        Out["Issuer"] = IO or ICn
        Vk = DerKids(Validity)
        if len(Vk) >= 2:
            Out["NotAfter"] = Vk[1][1].decode("ascii", "ignore")
        for Tag, Val in Fields:
            if Tag == 0xA3:
                ExtSeq = DerKids(Val)[0][1]
                for _, Ext in DerKids(ExtSeq):
                    Ek = DerKids(Ext)
                    if Ek and Ek[0][1] == b"\x55\x1d\x11":
                        Octet = Ek[-1][1]
                        _, _, Gn, _ = DerTLV(Octet, 0)
                        for GTag, GVal in DerKids(Gn):
                            if GTag == 0x82:
                                Out["Sans"].append(GVal.decode("ascii", "ignore"))
    except Exception:
        pass
    Out["Sans"] = sorted(set(Out["Sans"]))
    return Out


def Fingerprint(Title, Server, Body):
    T = (Title or "").lower(); S = (Server or "").lower()
    B = Body.lower() if isinstance(Body, (bytes, bytearray)) else str(Body or "").lower().encode()
    for Label, Kind, Titles, Servers, Bodies in SoftwareSigs:
        if any(X in T for X in Titles):
            return Label, Kind
        if any(X in S for X in Servers):
            return Label, Kind
        if any(X.encode() in B for X in Bodies):
            return Label, Kind
    return None, None


def CdnHint(H):
    Srv = ((H.get("Http") or {}).get("Server") or "").lower()
    for T in CdnServerTokens:
        if T in Srv:
            return T
    return None


def HasEnvToken(Name):
    Parts = re.split(r"[.\-_]", Name.lower())
    return any(P in EnvTokens for P in Parts)


def HasAuthPay(Name):
    N = Name.lower()
    return any(T in N for T in AuthPayTokens)


def Fetch(Http_, Url, Params=None, Timeout=None):
    Resp = Http_.Get(Url, Params, Timeout)
    if Resp is None:
        return None, "unreachable"
    if Resp.status_code == 403:
        return None, "blocked"
    if Resp.status_code != 200:
        return None, f"http {Resp.status_code}"
    return Resp, "ok"


def SrcCertspotterAggregator(Http_, Zone):
    Names, After = set(), None
    for _ in range(5):
        Params = {"domain": Zone, "include_subdomains": "true", "expand": "dns_names"}
        if After:
            Params["after"] = After
        Resp, Note = Fetch(Http_, "https://api.certspotter.com/v1/issuances", Params)
        if Resp is None:
            return Names, Note
        try:
            Rows = Resp.json()
        except ValueError:
            return Names, "bad json"
        if not Rows:
            break
        for Row in Rows:
            Names.update(Row.get("dns_names", []))
        After = Rows[-1].get("id")
        if not After:
            break
    return Names, "ok"


def SrcWayback(Http_, Zone):
    Resp, Note = Fetch(Http_, "https://web.archive.org/cdx/search/cdx",
                       {"url": Zone, "matchType": "domain", "output": "json",
                        "fl": "original", "collapse": "urlkey", "limit": "5000"}, 15)
    if Resp is None:
        return set(), Note
    try:
        Rows = Resp.json()
    except ValueError:
        return set(), "empty"
    Names = set()
    for Row in Rows[1:]:
        try:
            H = urlsplit(Row[0]).hostname
            if H:
                Names.add(H)
        except (ValueError, IndexError):
            pass
    return Names, "ok"


def SrcOtx(Http_, Zone):
    Resp, Note = Fetch(Http_, f"https://otx.alienvault.com/api/v1/indicators/domain/{Zone}/passive_dns")
    if Resp is None:
        return set(), Note
    try:
        Rows = Resp.json().get("passive_dns", [])
    except ValueError:
        return set(), "bad json"
    return {R.get("hostname", "") for R in Rows}, "ok"


def SrcHackerTarget(Http_, Zone):
    Resp, Note = Fetch(Http_, "https://api.hackertarget.com/hostsearch/", {"q": Zone})
    if Resp is None:
        return set(), Note
    Text = Resp.text or ""
    if "exceeded" in Text.lower() or Text.lower().startswith("error"):
        return set(), "rate-limited"
    return {L.split(",")[0] for L in Text.splitlines() if "," in L}, "ok"


def SrcUrlscan(Http_, Zone):
    Resp, Note = Fetch(Http_, "https://urlscan.io/api/v1/search/",
                       {"q": f"page.domain:{Zone}", "size": "100"})
    if Resp is None:
        return set(), Note
    try:
        Rows = Resp.json().get("results", [])
    except ValueError:
        return set(), "bad json"
    return {R.get("page", {}).get("domain", "") for R in Rows}, "ok"


Sources = [SrcCertspotterAggregator, SrcWayback, SrcOtx, SrcHackerTarget, SrcUrlscan]


def MakeResolver(ServerList):
    R = dns.resolver.Resolver(configure=True)
    if ServerList:
        R.nameservers = ServerList
    elif not R.nameservers:
        R.nameservers = ["1.1.1.1", "8.8.8.8"]
    R.timeout, R.lifetime = 2.0, 2.5
    return R


def IpVersion(X):
    try:
        return ipaddress.ip_address(X).version
    except ValueError:
        return 0


def DnsQuery(R, Name, RdType, Audit_):
    try:
        Out = [Rr.to_text() for Rr in R.resolve(Name, RdType)]
        Audit_.Write("dns", Name, Qtype=RdType, Server=",".join(R.nameservers),
                     Result="ok", Count=len(Out))
        return Out
    except dns.resolver.NXDOMAIN:
        Audit_.Write("dns", Name, Qtype=RdType, Result="nxdomain")
        return None
    except dns.resolver.NoAnswer:
        Audit_.Write("dns", Name, Qtype=RdType, Result="noanswer")
        return []
    except Exception as Err:
        Audit_.Write("dns", Name, Qtype=RdType, Result="error", Error=str(Err)[:120])
        return []


def ChainFromAnswer(Ans):
    Chain = []
    try:
        for Rrset in Ans.response.answer:
            if Rrset.rdtype == dns.rdatatype.CNAME:
                for Rr in Rrset:
                    Chain.append(Rr.target.to_text().rstrip(".").lower())
    except Exception:
        pass
    return Chain


def ResolveHost(Name, R, Audit_):

    Chain, V4 = [], []
    try:
        Ans = R.resolve(Name, "A")
        V4 = [X.to_text() for X in Ans if IpVersion(X.to_text()) == 4]
        Chain = ChainFromAnswer(Ans)
        Audit_.Write("dns", Name, Qtype="A", Result="ok", Count=len(V4))
    except dns.resolver.NXDOMAIN:
        Audit_.Write("dns", Name, Qtype="A", Result="nxdomain")
    except dns.resolver.NoAnswer:
        Audit_.Write("dns", Name, Qtype="A", Result="noanswer")
    except Exception as Err:
        Audit_.Write("dns", Name, Qtype="A", Result="error", Error=str(Err)[:120])
    V6 = [X for X in (DnsQuery(R, Name, "AAAA", Audit_) or []) if IpVersion(X) == 6]
    if not Chain and not V4:
        C = DnsQuery(R, Name, "CNAME", Audit_)
        if C:
            Chain = [C[0].rstrip(".").lower()]
    Out = {"Ips": sorted(set(V4)), "Ipv6": sorted(set(V6)), "CnameChain": Chain,
           "Resolved": bool(V4 or V6), "Dangling": False, "Takeover": False,
           "TakeoverService": None, "TerminalState": ""}
    if Chain:
        Term = Chain[-1]
        TV4 = DnsQuery(R, Term, "A", Audit_)
        TV6 = DnsQuery(R, Term, "AAAA", Audit_)
        HasAddr = bool(TV4 or TV6)
        Nx = TV4 is None and TV6 is None
        Out["TerminalState"] = "nxdomain" if Nx else ("no-address" if not HasAddr else "ok")
        if not HasAddr:
            Out["Dangling"] = True
            Svc = TakeoverService(Term)
            if Svc:
                Out["Takeover"] = True
                Out["TakeoverService"] = Svc
    return Out


def TakeoverService(Terminal):
    T = Terminal.lower()
    for Suffix, Service in TakeoverSuffixes:
        if T == Suffix or T.endswith("." + Suffix):
            return Service
    for Token, Service in TakeoverContains:
        if Token in T:
            return Service
    return None


def WildcardProbe(Zone, R, Audit_):
    Label = "".join(random.choices(string.ascii_lowercase, k=12))
    V4 = [X for X in (DnsQuery(R, f"{Label}.{Zone}", "A", Audit_) or []) if IpVersion(X) == 4]
    V6 = [X for X in (DnsQuery(R, f"{Label}.{Zone}", "AAAA", Audit_) or []) if IpVersion(X) == 6]
    return sorted(set(V4)), sorted(set(V6))


def TryAxfr(Zone, R, Audit_):
    NsHosts = [X.rstrip(".").lower() for X in (DnsQuery(R, Zone, "NS", Audit_) or [])]
    Found, Notes = set(), []
    for Ns in NsHosts[:4]:
        for Ip in (DnsQuery(R, Ns, "A", Audit_) or [])[:1]:
            Audit_.Write("axfr", Ip, Zone=Zone, Ns=Ns)
            try:
                Z = dns.zone.from_xfr(dns.query.xfr(Ip, Zone, timeout=5, lifetime=15))
                for Label, _ in Z.nodes.items():
                    Found.add(Zone if str(Label) == "@" else f"{Label}.{Zone}")
                Notes.append(f"{Ns}: OPEN ({len(Found)} records)")
            except Exception:
                Notes.append(f"{Ns}: refused")
    return Found, NsHosts, Notes or ["no NS records"]


def WildcardFor(Host, Zones):
    Best, BestLen = ([], []), -1
    for Zone, Z in Zones.items():
        if (Host == Zone or Host.endswith("." + Zone)) and len(Zone) > BestLen:
            if Z.get("WildcardIps") or Z.get("WildcardIpv6"):
                Best, BestLen = (Z.get("WildcardIps", []), Z.get("WildcardIpv6", [])), len(Zone)
    return Best


def IsWildcardHit(H, W4, W6):
    V4, V6 = set(H.get("Ips", [])), set(H.get("Ipv6", []))
    return bool((V4 and W4 and V4 <= set(W4)) or (V6 and W6 and V6 <= set(W6)))


def Permutations(Names, Zone, Cap=200):
    Out = set()
    Suff = "." + Zone
    for N in Names:
        if not N.endswith(Suff):
            continue
        Head = N[:-len(Suff)]
        if not Head:
            continue
        Labels = Head.split(".")
        Last = Labels[-1]
        M = re.match(r"^(.+?)[-_](" + "|".join(EnvTokens) + r")$", Last)
        if M:
            Base, Sep = M.group(1), Last[len(M.group(1))]
            for Tok in EnvTokens:
                Out.add(".".join(Labels[:-1] + [Base + Sep + Tok]) + Suff)
        for I, L in enumerate(Labels):
            if L in EnvTokens:
                for Tok in EnvTokens:
                    Cp = list(Labels); Cp[I] = Tok
                    Out.add(".".join(Cp) + Suff)
        M2 = re.match(r"^(.+?)(\d+)$", Last)
        if M2:
            Base, Num = M2.group(1), int(M2.group(2))
            for K in range(max(1, Num - 1), Num + 3):
                Out.add(".".join(Labels[:-1] + [Base + str(K)]) + Suff)
        if len(Out) >= Cap:
            break
    Out -= set(Names)
    return set(list(Out)[:Cap])


def LoadWords(Path_):
    if Path_:
        Raw = [W.strip().lower() for W in Path(Path_).read_text(encoding="utf-8").splitlines()
               if W.strip() and not W.startswith("#")]
    else:
        Raw = Wordlist
    return list(dict.fromkeys(Raw))


def LoadState(StatePath):
    if Path(StatePath).exists():
        try:
            return json.loads(Path(StatePath).read_text(encoding="utf-8"))
        except (ValueError, OSError):
            Warn("state unreadable, starting fresh")
    return {"Version": 1, "Runs": [], "Hosts": {}, "OutOfScope": {}, "Zones": {}}


def SaveState(StatePath, State_):
    Tmp = str(StatePath) + ".tmp"
    Path(Tmp).write_text(json.dumps(State_, indent=1, ensure_ascii=False), encoding="utf-8")
    try:
        os.chmod(Tmp, 0o600)
    except OSError:
        pass
    os.replace(Tmp, StatePath)


def ResolveMode(Args):
    if getattr(Args, "Active", False) and Args.PassiveOnly:
        Warn("--active and --passive-only together, staying passive")
        return True
    return not getattr(Args, "Active", False)


def BuildClusters(Hosts):
    Parent = {N: N for N in Hosts}

    def Find(X):
        while Parent[X] != X:
            Parent[X] = Parent[Parent[X]]; X = Parent[X]
        return X

    def Union(A, B):
        Ra, Rb = Find(A), Find(B)
        if Ra != Rb:
            Parent[Ra] = Rb

    AddrMap = {}
    for N, H in Hosts.items():
        Keys = list(H.get("Ips", [])) + list(H.get("Ipv6", []))
        Chain = H.get("CnameChain", [])
        if Chain:
            Keys.append("cname:" + Chain[-1])
        for K in Keys:
            if K in AddrMap:
                Union(N, AddrMap[K])
            else:
                AddrMap[K] = N
    Groups = {}
    for N in Hosts:
        Groups.setdefault(Find(N), []).append(N)
    Clusters = []
    for Root, Members in Groups.items():
        Cnt = {}
        for N in Members:
            for K in Hosts[N].get("Ips", []) + Hosts[N].get("Ipv6", []):
                Cnt[K] = Cnt.get(K, 0) + 1
        Key = max(Cnt, key=Cnt.get) if Cnt else Members[0]
        Clusters.append({"Key": Key, "Hosts": sorted(Members), "Size": len(Members)})
    Clusters.sort(key=lambda C: -C["Size"])
    return Clusters


def ScoreHost(Name, H, ClusterSize):
    if H.get("Takeover"):
        return 10, [f"takeover candidate: dangling CNAME to {H.get('TakeoverService') or 'hijackable service'}"]
    if H.get("Dangling"):
        return 9, ["dangling CNAME (alias target is dead)"]
    if not H.get("Resolved"):
        return 0, ["DNS does not resolve"]
    if not (H.get("Http") or {}).get("Ok"):
        return 1, ["no HTTP service on 80/443"]
    Score = 1; R = ["live web host"]
    if H.get("Software"):
        Score += 6; R.append(f"admin/software panel: {H['Software']}")
    if HasEnvToken(Name):
        Score += 3; R.append("staging/test/dev hostname")
    if HasAuthPay(Name):
        Score += 2; R.append("auth/payments-related name")
    Cdn = CdnHint(H)
    if Cdn:
        Score -= 1; R.append(f"behind CDN/WAF ({Cdn})")
    else:
        Score += 1; R.append("no CDN/WAF detected (bare origin)")
    if ClusterSize >= 4:
        Score -= 1; R.append(f"shared backend with {ClusterSize} hosts (one visit covers it)")
    return max(0, min(10, Score)), R


def NextAction(Name, H, ClusterSize):
    if H.get("Takeover"):
        return ("Confirm the CNAME target is genuinely unclaimed, then check the program's rules before doing anything — "
                "do not register or claim a takeover until you've verified it's in scope and dangling.")
    if H.get("Dangling"):
        return "Verify the alias target is dead and unclaimed; check program rules before any takeover attempt."
    Sw = H.get("Software")
    Actions = {
        "Wazuh": "Open the Wazuh dashboard and check for default/weak creds and unauthenticated API endpoints; review any exposed agent data.",
        "Grafana": "Check Grafana for anonymous access, default admin/admin, and public dashboards; note the version for known CVEs.",
        "Jellyfin": "Check Jellyfin for open registration, default accounts, and exposed media libraries.",
        "UniFi Network": "Check the UniFi controller login for default creds and an exposed management API.",
        "phpMyAdmin": "Check phpMyAdmin for unauthenticated access or default creds; confirm it's meant to be public at all.",
        "Keycloak": "Check Keycloak realm config, open registration, and admin-console exposure.",
        "LibreNMS": "Check LibreNMS for default creds and unauthenticated graphs/API; review exposed device data.",
        "Zabbix": "Check Zabbix for default Admin/zabbix creds and guest access.",
        "Portainer": "Check Portainer for an unauthenticated admin init or weak creds.",
        "Proxmox": "Check the Proxmox login for default creds and exposed API.",
        "cPanel/WHM": "Check cPanel/WHM for default creds and exposed hosting controls.",
        "Nextcloud": "Check Nextcloud for open registration, weak creds, and public shares.",
        "GitLab": "Check GitLab for open registration, public projects, and version-specific CVEs.",
        "Jenkins": "Check Jenkins for unauthenticated script console / build access.",
        "pfSense/OPNsense": "Check the firewall web UI for default creds and exposed management.",
    }
    if Sw in Actions:
        Base = Actions[Sw]
    elif Sw:
        Base = f"Identify the {Sw} version and check for default creds / unauthenticated endpoints."
    elif HasEnvToken(Name):
        Base = "Staging/test box — check for weaker auth, debug endpoints, and default creds that prod wouldn't have."
    elif HasAuthPay(Name):
        Base = "Auth/payment surface — review login flows, rate limiting, and token/session handling carefully."
    elif not (H.get("Http") or {}).get("Ok"):
        Base = "No HTTP service; deprioritize unless DNS-only services matter here."
    else:
        Base = "Live web host with no CDN/WAF in front — review the app directly."
    if ClusterSize >= 4 and not H.get("Takeover") and not H.get("Dangling"):
        Base += f" Shares a backend with {ClusterSize - 1} other names; test one representative host rather than all of them."
    return Base


def Discover(Args):
    if not getattr(Args, "ScopeFile", None):
        Die("discover needs a target (or run with no args for the menu)")
    if not Path(Args.ScopeFile).exists():
        Die(f"scope file not found: {Args.ScopeFile}")
    try:
        Scope_ = Scope(Args.ScopeFile)
    except ValueError as E:
        Die(f"bad scope file: {E}")

    Ctl.Stop.clear()
    Workers = max(1, min(64, Args.Concurrency))
    DnsWorkers = max(1, min(64, getattr(Args, "DnsWorkers", Cfg.DnsThreads)))
    Audit_ = Audit(Args.AuditPath)
    Http_ = Http(Audit_)
    R = MakeResolver([S.strip() for S in (Args.Resolvers or "").split(",") if S.strip()])

    if Path(Args.StatePath).exists():
        shutil.copyfile(Args.StatePath, str(Args.StatePath) + ".prev")
        try:
            os.chmod(str(Args.StatePath) + ".prev", 0o600)
        except OSError:
            pass
    State_ = LoadState(Args.StatePath)
    HadPriorRuns = bool(State_["Runs"])

    RunStart = NowIso()
    Passive = ResolveMode(Args)
    Mode = "passive" if Passive else "active"
    Enumerate = any(M in ("tree", "sub") for _, M in Scope_.Include)

    Info(f"scope {Paint(Args.ScopeFile, Pal.White)} · {len(Scope_.Include)} rules · "
         f"{'enumerate' if Enumerate else 'exact-hosts'} · workers {Workers}/{DnsWorkers}")
    if Passive:
        Good("MODE: PASSIVE ONLY, third party indexes & DNS via resolvers, zero packets to target infra")
    else:
        Warn("MODE: ACTIVE, AXFR will contact the target's own nameservers (explicit opt-in via --active)")
    if sys.stdin.isatty():
        Sub("tip: Ctrl+C pauses the scan · add -v to see every host live", 1)

    Candidates, OutSeen, InfoByHost = {}, {}, {}
    SourceYield = {Fn.__name__.replace("Src", "").lower(): 0 for Fn in Sources}
    SourceNotes = {}
    Blocked = set()

    for N in State_["Hosts"]:
        if Scope_.Match(N):
            Candidates.setdefault(N, set())
    if not Enumerate:
        for B, M in Scope_.Include:
            if M == "exact":
                Candidates.setdefault(B, set()).add("scope")
        Info(f"exact-host mode: {len(Candidates)} listed host(s), no subdomain enumeration")

    def Keep(Raw, Tag):
        N = CleanName(Raw)
        if not N:
            Audit_.Write("drop", str(Raw)[:200], Reason="invalid-name", Source=Tag)
            return 0
        if Scope_.Match(N):
            Candidates.setdefault(N, set()).add(Tag)
            return 1
        OutSeen.setdefault(N, set()).add(Tag)
        return 0

    def PhasePassive():
        Jobs = [(Fn, Z) for Z in Scope_.QueryZones for Fn in Sources]

        def Work(J):
            if Ctl.Stop.is_set():
                return None
            Fn, Z = J
            if Fn.__name__.replace("Src", "").lower() in Blocked:
                return set(), "blocked"
            return Fn(Http_, Z)

        def OnRes(J, Res):
            Fn, Z = J
            Tag = Fn.__name__.replace("Src", "").lower()
            Names, Note = (set(), "failed") if not Res else Res
            SourceYield[Tag] += sum(Keep(Raw, Tag) for Raw in Names)
            if Note == "blocked":
                if Tag not in Blocked:
                    Info(f"{Tag} returned 403 (blocked) — skipping it for the rest of this run")
                    Blocked.add(Tag)
                SourceNotes[Tag] = "blocked"
            elif Note != "ok":
                SourceNotes[Tag] = Note

        RunPool(Work, Jobs, Workers, OnRes, Label="passive sources")
        Info("passive  " + " · ".join(
            f"{T} {SourceYield[T]}" + (f" ({SourceNotes[T]})" if T in SourceNotes else "")
            for T in sorted(SourceYield)))

    def PhaseAxfr():
        for Zone in Scope_.ZoneCuts:
            if Ctl.Stop.is_set():
                break
            Found, NsHosts, Notes = TryAxfr(Zone, R, Audit_)
            Z = State_["Zones"].setdefault(Zone, {})
            Z["Ns"], Z["Axfr"] = NsHosts, Notes
            for Raw in Found:
                Keep(Raw, "axfr")
            Info(f"axfr     {Zone}: " + "; ".join(Notes))

    def PhaseWildcard():
        for Zone in Scope_.AllBases:
            if Ctl.Stop.is_set():
                break
            W4, W6 = WildcardProbe(Zone, R, Audit_)
            Z = State_["Zones"].setdefault(Zone, {})
            Z["WildcardIps"], Z["WildcardIpv6"] = W4, W6
            if W4 or W6:
                Warn(f"wildcard DNS on {Zone}, matching answers get flagged, not dropped")

    def ResolveJobs(Names, Tag):
        Stat = {"Live": 0}

        def Work(N):
            if Ctl.Stop.is_set():
                return None
            return ResolveHost(N, R, Audit_)

        def OnRes(N, Info_):
            if not Info_:
                return
            if Tag:
                Candidates.setdefault(N, set()).add(Tag)
            InfoByHost[N] = Info_
            if Info_.get("Resolved"):
                Stat["Live"] += 1
            if Info_.get("Takeover"):
                Alert(f"{N} -> TAKEOVER-CANDIDATE ({Info_['TakeoverService']}) via {Info_['CnameChain'][-1]}")
            elif Cfg.Verbose >= 2 and Info_.get("Resolved"):
                Addrs = ", ".join(Info_["Ips"] + Info_["Ipv6"])
                Hit(f"{Paint(N, Pal.White)} -> {Paint(Addrs, Pal.Cyan)}")
        RunPool(Work, Names, DnsWorkers, OnRes, Label="resolving", StatFn=lambda: f"{Stat['Live']} live")

    def PhaseResolve():
        Todo = sorted(Candidates)
        if not Todo:
            return
        Step(f"resolving {len(Todo)} names")
        ResolveJobs(Todo, None)

    def PhasePermute():
        Known = set(Candidates)
        New = set()
        for Zone in Scope_.ZoneCuts:
            for N in Permutations(Known, Zone):
                if N not in Candidates and Scope_.Match(N):
                    New.add(N)
        if not New:
            return
        Step(f"permutation siblings: {len(New)} candidates")
        ResolveJobs(sorted(New), "permute")

    def PhaseEnrich():
        Todo = [N for N in sorted(Candidates) if InfoByHost.get(N, {}).get("Resolved")]
        if not Todo:
            return
        Step(f"HTTP enrichment: {len(Todo)} live hosts")
        Stat = {"Ok": 0}

        def Work(N):
            if Ctl.Stop.is_set():
                return None
            return Http_.Probe(N)

        def OnRes(N, Res):
            if not Res:
                return
            InfoByHost.setdefault(N, {})["Http"] = {
                "Ok": Res["Ok"], "Status": Res["Status"], "Title": Res["Title"],
                "Server": Res["Server"], "Location": Res["Location"],
                "Scheme": Res["Scheme"], "BodyLen": Res["BodyLen"]}
            InfoByHost[N]["Tls"] = Res.get("Tls")
            Label, Kind = Fingerprint(Res["Title"], Res["Server"], Res.get("Body", b""))
            InfoByHost[N]["Software"] = Label
            InfoByHost[N]["SoftwareKind"] = Kind
            if Res["Ok"]:
                Stat["Ok"] += 1
            if Cfg.Verbose >= 2 and Res["Ok"]:
                Bits = [f"{Res['Status']}"]
                if Res["Title"]:
                    Bits.append(Res["Title"][:48])
                if Res["Server"]:
                    Bits.append(Res["Server"])
                Tag = f" [{Label}]" if Label else ""
                Hit(f"{Paint(N, Pal.White)} {Paint(' · '.join(Bits), Pal.Cyan)}{Paint(Tag, Pal.Yellow)}")
        RunPool(Work, Todo, Workers, OnRes, Label="enriching", StatFn=lambda: f"{Stat['Ok']} up")

    def PhaseBrute():
        Words = LoadWords(Args.Wordlist)
        for Zone in Scope_.ZoneCuts:
            if Ctl.Stop.is_set():
                break
            Jobs = [f"{W}.{Zone}" for W in Words if f"{W}.{Zone}" not in Candidates]
            Step(f"brute {Zone}: {len(Jobs)} words")
            ResolveJobs(Jobs, "brute")

    try:
        if Enumerate:
            Phase("passive sources", PhasePassive)
            if not Passive:
                Phase("zone transfer (AXFR)", PhaseAxfr)
            Phase("wildcard probes", PhaseWildcard)
        Phase("resolving hosts", PhaseResolve)
        if Enumerate and not getattr(Args, "NoPermute", False):
            Phase("permutation siblings", PhasePermute)
        if not getattr(Args, "NoEnrich", False):
            Phase("http enrichment", PhaseEnrich)
        if Enumerate and Args.Brute:
            Phase("dns brute force", PhaseBrute)
    except ScanAbort as E:
        Warn("scan aborted by user")
        Finalize(Args, Scope_, State_, Candidates, InfoByHost, OutSeen,
                 SourceYield, RunStart, Mode, Partial=True, Save=E.Save, FirstEver=not HadPriorRuns)
        sys.exit(130)

    Finalize(Args, Scope_, State_, Candidates, InfoByHost, OutSeen,
             SourceYield, RunStart, Mode, Partial=False, Save=True, FirstEver=not HadPriorRuns)


def HostFlags(H, RunStart, FirstEver=False):
    Flags = []
    if not FirstEver and H.get("FirstSeen", "") >= RunStart:
        Flags.append("new")
    if H.get("Takeover"):
        Flags.append("TAKEOVER-CANDIDATE")
    elif H.get("Dangling"):
        Flags.append("dangling")
    if H.get("Software"):
        Flags.append(H["Software"])
    if H.get("WildcardHit"):
        Flags.append("wc")
    if not H.get("Resolved"):
        Flags.append("down")
    if H.get("CnameChain") and not H.get("Dangling"):
        Flags.append("cname")
    return ",".join(Flags)


def Finalize(Args, Scope_, State_, Candidates, InfoByHost, OutSeen, SourceYield, RunStart, Mode, Partial, Save, FirstEver):
    NewCount = 0
    for N, Srcs in Candidates.items():
        if not Scope_.Match(N):
            continue
        if N not in State_["Hosts"]:
            NewCount += 1
            State_["Hosts"][N] = {"FirstSeen": RunStart, "Sources": [],
                                  "Status": "untested", "Note": "", "StatusTs": ""}
        H = State_["Hosts"][N]
        H.setdefault("Status", "untested"); H.setdefault("Note", ""); H.setdefault("StatusTs", "")
        H["Sources"] = sorted(set(H.get("Sources", [])) | Srcs)
        H["LastChecked"] = RunStart
        Info_ = InfoByHost.get(N)
        if Info_:
            H.update(Info_)
        W4, W6 = WildcardFor(N, State_["Zones"])
        H["WildcardHit"] = IsWildcardHit(H, W4, W6)
        if Srcs or H.get("Resolved"):
            H["LastSeen"] = RunStart
    for N, Srcs in OutSeen.items():
        O = State_["OutOfScope"].setdefault(N, {"Sources": []})
        O["Sources"] = sorted(set(O["Sources"]) | Srcs)
        O["LastSeen"] = RunStart

    State_["Scope"] = {"Path": str(Args.ScopeFile), "Rules": Scope_.RawRules}
    Hosts = ScopedHosts(State_)

    Clusters = BuildClusters(Hosts)
    ClusterSize = {}
    for C in Clusters:
        for N in C["Hosts"]:
            ClusterSize[N] = C["Size"]
    for N, H in Hosts.items():
        Sc, Rs = ScoreHost(N, H, ClusterSize.get(N, 1))
        H["Score"] = Sc; H["Reasons"] = Rs
        H["NextAction"] = NextAction(N, H, ClusterSize.get(N, 1))
        H["ClusterSize"] = ClusterSize.get(N, 1)

    Live = sum(1 for H in Hosts.values() if H.get("Resolved"))
    Wc = sum(1 for H in Hosts.values() if H.get("WildcardHit"))
    Tk = sum(1 for H in Hosts.values() if H.get("Takeover"))
    Dg = sum(1 for H in Hosts.values() if H.get("Dangling"))
    Covered = sum(1 for H in Hosts.values() if H.get("Status") in ("tested-clean", "reported"))
    Run = {"RunId": RunStart, "Mode": Mode, "Brute": bool(Args.Brute), "Partial": Partial,
           "FirstEver": FirstEver, "Hosts": len(Hosts), "Resolved": Live, "NewHosts": NewCount,
           "WildcardHits": Wc, "Takeovers": Tk, "Dangling": Dg, "Covered": Covered,
           "Clusters": len(Clusters), "OutOfScope": len(State_["OutOfScope"]),
           "SourceYield": SourceYield, "StatePath": Args.StatePath, "AuditPath": Args.AuditPath}
    State_["Runs"] = (State_["Runs"] + [Run])[-50:]

    if Save:
        SaveState(Args.StatePath, State_)
        if Args.ReportPath:
            RenderReport(State_, Args.ReportPath)
        if Args.JsonOut:
            Path(Args.JsonOut).write_text(json.dumps(
                {"Run": Run, "Hosts": Hosts, "Zones": State_["Zones"]},
                indent=1, ensure_ascii=False, default=str), encoding="utf-8")
            try:
                os.chmod(Args.JsonOut, 0o600)
            except OSError:
                pass
    PrintSummary(State_, Run, Args, Save)


def Triage(State_, Run):
    Hosts = ScopedHosts(State_)
    Clusters = BuildClusters(Hosts)
    Covered = {N: H for N, H in Hosts.items() if H.get("Status") in ("tested-clean", "reported")}
    Active = {N: H for N, H in Hosts.items() if N not in Covered}
    Crit = sorted([(N, H) for N, H in Active.items() if H.get("Takeover") or H.get("Dangling")],
                  key=lambda X: -X[1].get("Score", 0))
    Notable = sorted([(N, H) for N, H in Active.items()
                      if (H.get("Software") or HasEnvToken(N) or HasAuthPay(N))
                      and not (H.get("Takeover") or H.get("Dangling"))],
                     key=lambda X: -X[1].get("Score", 0))
    Start = sorted([(N, H) for N, H in Active.items() if H.get("Score", 0) > 0],
                   key=lambda X: -X[1].get("Score", 0))[:5]
    Used = {N for N, _ in Start} | {N for N, _ in Crit} | {N for N, _ in Notable}
    Rest = sorted([(N, H) for N, H in Active.items() if N not in Used], key=lambda X: X[0])
    return Hosts, Clusters, Covered, Crit, Notable, Start, Rest


def OverviewText(State_, Run, Clusters, Crit, Notable):
    Hosts = ScopedHosts(State_)
    Total = len(Hosts); Live = Run["Resolved"]; Backends = len(Clusters)
    Staging = sum(1 for N in Hosts if HasEnvToken(N))
    S = f"Found {Live} live host{'s' if Live != 1 else ''} across roughly {Backends} distinct backend{'s' if Backends != 1 else ''} ({Total} hostnames total)."
    if Crit:
        S += f" {len(Crit)} look like dangling/takeover candidates worth verifying first."
    if Notable:
        S += f" {len(Notable)} are self-hosted admin/monitoring or sensitive surfaces worth a manual look."
    if Staging:
        S += f" {Staging} {'is an' if Staging == 1 else 'are'} explicit test/staging instance{'s' if Staging != 1 else ''}."
    if Run.get("Covered"):
        S += f" {Run['Covered']} already marked covered."
    return S


def PrintSummary(State_, Run, Args, Saved):
    Hdr("SUMMARY")
    if Run.get("Partial"):
        print(Paint("  (Partial run, interrupted before completion)", Pal.Yellow))
    Hosts, Clusters, Covered, Crit, Notable, Start, Rest = Triage(State_, Run)
    print("  " + OverviewText(State_, Run, Clusters, Crit, Notable))
    print(Paint("  Suggested first pass: ~15 min each on the top hosts below before going wider.", Pal.Grey))
    Arrow = Glyph("➜", "->")
    if Start:
        print()
        print(Paint("  START HERE:", Pal.Bold + Pal.Green))
        for N, H in Start:
            print(f"    {Paint(Arrow, Pal.Green)} {Paint(N, Pal.Bold + Pal.White)}  "
                  f"{Paint(str(H.get('Score', 0)) + '/10', Pal.Cyan)}")
            print(f"        {Paint('; '.join(H.get('Reasons', [])), Pal.Grey)}")
            print(f"        {Paint(H.get('NextAction', ''), Pal.White)}")
    if Crit:
        print()
        print(Paint(f"  CRITICAL ({len(Crit)}):", Pal.Bold + Pal.Red))
        for N, H in Crit:
            print(f"    {Paint(Arrow, Pal.Red)} {N}  {Paint('; '.join(H.get('Reasons', [])), Pal.Grey)}")
    if Notable:
        print(Paint(f"  NOTABLE ({len(Notable)}):", Pal.Bold + Pal.Yellow) +
              Paint(" " + ", ".join(N for N, _ in Notable[:12]) + (" …" if len(Notable) > 12 else ""), Pal.Grey))
    Shared = [C for C in Clusters if C["Size"] >= 2]
    if Shared:
        print(Paint(f"  CLUSTERS: {len(Shared)} shared backends, e.g. " +
                    ", ".join(f"{C['Key']} ({C['Size']})" for C in Shared[:4]), Pal.Grey))
    if Covered:
        print(Paint(f"  ALREADY COVERED: {len(Covered)} hosts hidden from the lists above", Pal.Grey))
    print()
    Good(f"{Run['Hosts']} hosts · {Run['Resolved']} live · {Run['Clusters']} backends · "
         f"{Run['Takeovers']} takeover · {Run['Dangling']} dangling · {Run['Covered']} covered · "
         f"{Run['OutOfScope']} out-of-scope (never probed)")
    if Saved:
        Rp = Args.ReportPath or "(no txt report)"
        Info(f"report: {Paint(Rp, Pal.White)} · state: {Args.StatePath} · audit: {Args.AuditPath}")
        Sub("mark progress: python subrecon.py mark <host> --status tested-clean", 1)
    else:
        Warn("Quit without saving, nothing written")


def Cut(S, N):
    S = str(S)
    return S if len(S) <= N else S[:N - 1] + "…"


def RenderReport(State_, ReportPath):
    Run = State_["Runs"][-1] if State_.get("Runs") else {}
    RunStart = Run.get("RunId", "")
    Hosts, Clusters, Covered, Crit, Notable, Start, Rest = Triage(State_, Run)
    L = ["=" * 78, " Subrecon - triage report",
         f" generated {NowIso()}   run {RunStart}   mode {Run.get('Mode', '?')}"
         + ("   [PARTIAL]" if Run.get("Partial") else ""),
         f" scope: {State_.get('Scope', {}).get('Path', '?')}"]
    L += [f"   {R}" for R in State_.get("Scope", {}).get("Rules", [])]
    L += ["-" * 78, " " + OverviewText(State_, Run, Clusters, Crit, Notable),
          " Suggested first pass: ~15 min each on the top hosts below before going wider."]

    def Block(Title, Items, WithAction=True):
        L.append("-" * 78)
        L.append(f" {Title} ({len(Items)})")
        if not Items:
            L.append("   none")
        for N, H in Items:
            L.append(f"   {N}  [{H.get('Score', 0)}/10]")
            L.append(f"      why: {'; '.join(H.get('Reasons', []))}")
            if WithAction:
                L.append(f"      do:  {H.get('NextAction', '')}")

    Block("START HERE (top 5 by score)", Start)
    Block("CRITICAL - takeover / dangling (verify before claiming)", Crit)
    Block("NOTABLE TARGETS - admin panels, staging, auth/payments", Notable)

    L.append("-" * 78)
    Shared = [C for C in Clusters if C["Size"] >= 2]
    L.append(f" INFRASTRUCTURE CLUSTERS ({len(Shared)} shared backends)")
    for C in Shared:
        L.append(f"   {C['Key']}  ({C['Size']} names, same backend)")
        for N in C["Hosts"]:
            Mark = " [covered]" if N in Covered else ""
            L.append(f"      - {N}{Mark}")
    if not Shared:
        L.append("   none")

    L.append("-" * 78)
    L.append(f" EVERYTHING ELSE ({len(Rest)})")
    for N, H in Rest:
        Http_ = H.get("Http") or {}
        Bits = []
        if Http_.get("Status"):
            Bits.append(str(Http_["Status"]))
        if Http_.get("Title"):
            Bits.append(Http_["Title"][:48])
        L.append(f"   {Cut(N, 40):<40} {' · '.join(Bits)}")

    L.append("-" * 78)
    L.append(f" ALREADY COVERED ({len(Covered)})")
    for N, H in sorted(Covered.items()):
        Note = f" — {H['Note']}" if H.get("Note") else ""
        L.append(f"   {N}  [{H.get('Status')}]{Note}")
    if not Covered:
        L.append("   none")

    L.append("-" * 78)
    L.append(" HOUSEKEEPING")
    L.append("   source yield: " + "  ".join(f"{K} {V}" for K, V in sorted(Run.get("SourceYield", {}).items())))
    L.append(f"   out-of-scope sightings (never probed): {Run.get('OutOfScope', 0)}")
    L.append(f"   state: {Run.get('StatePath', '?')}   audit: {Run.get('AuditPath', '?')}")
    L.append("   next: python subrecon.py mark <host> --status tested-clean   |   python subrecon.py diff")
    L.append("=" * 78)
    Path(ReportPath).write_text("\n".join(L) + "\n", encoding="utf-8")
    try:
        os.chmod(ReportPath, 0o600)
    except OSError:
        pass


def CmdDiff(Args):
    Cur = LoadState(Args.StatePath)
    PrevPath = str(Args.StatePath) + ".prev"
    if not Path(PrevPath).exists():
        Die("No previous snapshot yet, run discover twice, then diff")
    Prev = json.loads(Path(PrevPath).read_text(encoding="utf-8"))
    Match = RulesMatcher(Cur.get("Scope", {}).get("Rules", []))
    CurH = {N: H for N, H in Cur.get("Hosts", {}).items() if Match(N)}
    PrevH = {N: H for N, H in Prev.get("Hosts", {}).items() if Match(N)}
    New = sorted(set(CurH) - set(PrevH))
    Both = sorted(set(CurH) & set(PrevH))
    Hdr("DIFF VS PREVIOUS RUN (current scope)")
    Rows = []
    for N in New:
        Rows.append(("new", N, ",".join(CurH[N].get("Ips", []) + CurH[N].get("Ipv6", []))))
    for N in Both:
        if bool(PrevH[N].get("Resolved")) != bool(CurH[N].get("Resolved")):
            Rows.append(("status", N, f"{'live' if PrevH[N].get('Resolved') else 'down'} -> "
                                      f"{'live' if CurH[N].get('Resolved') else 'down'}"))
        if set(PrevH[N].get("Ips", [])) != set(CurH[N].get("Ips", [])) or \
           set(PrevH[N].get("Ipv6", [])) != set(CurH[N].get("Ipv6", [])):
            Rows.append(("ips", N, "address change"))
        if bool(PrevH[N].get("Takeover")) != bool(CurH[N].get("Takeover")):
            Rows.append(("takeover", N, f"{'cleared' if PrevH[N].get('Takeover') else 'NEW candidate'}"))
        if set(PrevH[N].get("Sources", [])) < set(CurH[N].get("Sources", [])):
            Added = set(CurH[N].get("Sources", [])) - set(PrevH[N].get("Sources", []))
            Rows.append(("source", N, "+" + ",".join(sorted(Added))))
    if not Rows:
        Good("no changes since last run")
        return
    for Kind, N, Detail in Rows:
        Col = Pal.Red if Kind == "takeover" else (Pal.Cyan if Kind == "new" else Pal.Yellow)
        Info(f"{Paint(Kind.ljust(9), Col)} {Paint(N, Pal.White)}  {Paint(Detail, Pal.Grey)}")


def CmdMark(Args):
    State_ = LoadState(Args.StatePath)
    H = NormalizeHost(Args.Host)
    if not H or H not in State_["Hosts"]:
        Die(f"host not in state: {Args.Host}")
    Entry = State_["Hosts"][H]
    Entry["Status"] = Args.Status
    Entry["Note"] = Args.Note or ""
    Entry["StatusTs"] = NowIso()
    SaveState(Args.StatePath, State_)
    Good(f"{H} -> {Args.Status}" + (f" ({Args.Note})" if Args.Note else ""))


def Doctor(Args):
    Hdr("SELF-DOCTOR")
    Rows = []
    Rows.append(("python", ".".join(map(str, sys.version_info[:3])), sys.version_info >= (3, 8)))
    import platform
    Rows.append(("os", platform.system() + " " + (platform.release() or ""), True))
    Rows.append(("requests", getattr(requests, "__version__", "?"), True))
    try:
        from importlib.metadata import version as PkgVersion
        DnsVer = PkgVersion("dnspython")
    except Exception:
        DnsVer = "present"
    Rows.append(("dnspython", DnsVer, True))
    Rows.append(("ssl module", "yes" if ssl else "no (https enrichment skipped)", ssl is not None))
    R = MakeResolver([])
    Rows.append(("resolvers", ",".join(R.nameservers), True))
    Ok = bool(DnsQuery(R, "example.com", "A", NullAudit()))
    Rows.append(("dns resolution", "ok" if Ok else "FAILED", Ok))
    try:
        TouchPrivate(".subrecon_doctor_test")
        Mode = oct(os.stat(".subrecon_doctor_test").st_mode & 0o777)
        os.remove(".subrecon_doctor_test")
        Rows.append(("Private files", Mode, Mode == "0o600"))
    except Exception as E:
        Rows.append(("private files", str(E), False))
    for Name, Val, Ok in Rows:
        (Good if Ok else Warn)(f"{Name.ljust(16)} {Val}")
    if Ok:
        Good("Core capabilities healthy, ready to scan")


def BuildScopePath(Raw):

    if os.path.isfile(Raw):
        Rules = []
        for Ln in Path(Raw).read_text(encoding="utf-8").splitlines():
            Ln = Ln.split("#", 1)[0].strip()
            if not Ln:
                continue
            if Ln.startswith(("!", "=", "*.")):
                Rules.append(Ln)
                continue
            H = HostFromInput(Ln)
            if H:
                Rules.append("=" + H)
        if not any(not R.startswith("!") for R in Rules):
            raise ValueError("file has no usable domains")
        Path("scope.txt").write_text("\n".join(Rules) + "\n", encoding="utf-8")
        Scope("scope.txt")
        return "scope.txt"
    Rules, Bad = [], []
    for T in re.split(r"[,\s]+", Raw.strip()):
        if not T:
            continue
        if T.startswith(("!", "=", "*.")):
            Rules.append(T)
            continue
        H = HostFromInput(T)
        if H:
            Rules.append(H)
        else:
            Bad.append(T)
    if Bad:
        Warn("ignoring not-a-domain: " + ", ".join(Bad))
    if not any(not R.startswith("!") for R in Rules):
        raise ValueError("Give at least one domain, like example.com")
    Path("scope.txt").write_text("\n".join(Rules) + "\n", encoding="utf-8")
    Scope("scope.txt")
    return "scope.txt"


def AskScopeFile():
    print(Paint("  What are you allowed to test? Type a domain, it locks to that domain + its subdomains.", Pal.Grey))
    print(Paint("  Examples:  example.com OR example.com, corp.example.com OR targets.txt", Pal.Grey))
    while True:
        Raw = Prompt("Domain(s) or file", Default="").strip()
        if not Raw:
            Warn("Type a domain to continue")
            continue
        try:
            P = BuildScopePath(Raw)
        except ValueError as E:
            Warn(str(E))
            continue
        Sc = Scope(P)
        if all(M == "exact" for _, M in Sc.Include):
            Good(f"locked to {len(Sc.Include)} exact host(s) - no subdomain enumeration")
        else:
            Good(f"locked to {', '.join(Sc.AllBases)} + subdomains")
        return P


def AskReport(DefaultBase="report"):
    if Prompt("save a report file?", Default="y", Choices=["y", "n"]) != "y":
        return None, None
    Fmt = Prompt("format", Default="txt", Choices=["txt", "json", "both"])
    Name = Prompt("file name (no extension)", Default=DefaultBase)
    Name = re.sub(r"[^A-Za-z0-9._-]", "_", Name).strip("._") or DefaultBase
    Rp = Name + ".txt" if Fmt in ("txt", "both") else None
    Jo = Name + ".json" if Fmt in ("json", "both") else None
    return Rp, Jo


def IsExactScope(ScopePath):
    try:
        return all(M == "exact" for _, M in Scope(ScopePath).Include)
    except Exception:
        return False


def PromptConfig(Args, Wizard):
    if Wizard:
        Hdr("WIZARD")
        print(Paint("  A few questions, press enter to accept the (default).", Pal.Grey))
        print(Paint("  Passive = looks things up, never touches the target.", Pal.Grey))
        print(Paint("  Active  = also tries a zone transfer against the target's nameservers.\n", Pal.Grey))
    if not getattr(Args, "ScopeFile", None):
        if getattr(Args, "Target", None):
            Args.ScopeFile = BuildScopePath(Args.Target)
        else:
            Args.ScopeFile = AskScopeFile()
    Exact = IsExactScope(Args.ScopeFile)
    if Exact:
        Args.Brute = False; Args.NoPermute = True; Args.Active = False
        Info("file mode: scanning only the listed hosts (no subdomains, no brute)")
    else:
        Args.Brute = Prompt("Try harder? Brute force common subdomains (slower)", Default="n", Choices=["y", "n"]) == "y"
        if Args.Brute:
            Args.Wordlist = Prompt("wordlist file (blank = built-in ~170 names)", Default=Args.Wordlist or "") or None
        Args.NoPermute = Prompt("guess sibling names (api-prod -> api-dev, api-v2)?", Default="y", Choices=["y", "n"]) == "n"
        Args.Active = Prompt("Allow active zone-transfer (AXFR) checks?", Default="n", Choices=["y", "n"]) == "y"
    Base = re.sub(r"[^A-Za-z0-9._-]", "_", Scope(Args.ScopeFile).AllBases[0])
    Args.ReportPath, Args.JsonOut = AskReport(Base)
    if Wizard:
        Args.Concurrency = PromptInt("Parallel workers", Args.Concurrency, 1, 64)
        Args.Resolvers = Prompt("Custom DNS resolvers (blank = auto)", Default=Args.Resolvers or "")
        Mode = "passive" if ResolveMode(Args) else "active"
        Info(f"ready: {Mode} · brute {'on' if Args.Brute else 'off'} · workers {Args.Concurrency}")
        if Prompt("run it?", Default="y", Choices=["y", "n"]) != "y":
            Fail("cancelled"); sys.exit(0)
    return Args


def QuickScan():
    Hdr("SCAN")
    Args = BuildParser().parse_args(["discover"])
    Args.ScopeFile = AskScopeFile()
    if IsExactScope(Args.ScopeFile):
        Args.Brute = False; Args.NoPermute = True; Args.Active = False
        Info("file mode: scanning only the listed hosts (no subdomains, no brute)")
    else:
        Args.Brute = Prompt("Try harder? Brute force common subdomains (slower)", Default="n", Choices=["y", "n"]) == "y"
        Args.Active = Prompt("Allow active zone transfer (AXFR) checks?", Default="n", Choices=["y", "n"]) == "y"
    Base = re.sub(r"[^A-Za-z0-9._-]", "_", Scope(Args.ScopeFile).AllBases[0])
    Args.ReportPath, Args.JsonOut = AskReport(Base)
    Discover(Args)


def Launcher():
    Hdr("HOW DO YOU WANT TO RUN")
    print(f"   {Paint('1', Pal.Cyan)}  {Paint('Scan', Pal.White)}         {Paint('- type a domain and go', Pal.Grey)}")
    print(f"   {Paint('2', Pal.Cyan)}  {Paint('Wizard', Pal.White)}       {Paint('- guided, every option step by step', Pal.Grey)}")
    print(f"   {Paint('3', Pal.Cyan)}  {Paint('Parameters', Pal.White)}   {Paint('- CLI flags for scripting', Pal.Grey)}")
    print(f"   {Paint('4', Pal.Cyan)}  {Paint('Doctor', Pal.White)}       {Paint('- self-diagnose this device', Pal.Grey)}")
    print(f"   {Paint('5', Pal.Cyan)}  {Paint('Quit', Pal.White)}")
    print()
    Choice = Prompt("Choose", Default="1", Choices=["1", "2", "3", "4", "5"])
    if Choice == "1":
        QuickScan()
    elif Choice == "2":
        Discover(PromptConfig(BuildParser().parse_args(["discover"]), Wizard=True))
    elif Choice == "3":
        BuildParser().print_help()
        print(Paint("\nrun e.g.:  subrecon.py discover example.com", Pal.Grey))
    elif Choice == "4":
        Doctor(BuildParser().parse_args(["doctor"]))


def BuildParser():
    Common = argparse.ArgumentParser(add_help=False)
    Common.add_argument("Target", nargs="?", default=None, help="domain(s)/URL(s) to test; auto-builds the scope")
    Common.add_argument("--scope-file", dest="ScopeFile")
    Common.add_argument("--active", dest="Active", action="store_true",
                        help="explicit opt-in to active probes (AXFR); default is passive-only")
    Common.add_argument("--passive-only", dest="PassiveOnly", action="store_true",
                        help="force passive (already the default)")
    Common.add_argument("--brute", dest="Brute", action="store_true")
    Common.add_argument("--wordlist", dest="Wordlist")
    Common.add_argument("--no-permute", dest="NoPermute", action="store_true")
    Common.add_argument("--no-enrich", dest="NoEnrich", action="store_true", help="skip HTTP enrichment (DNS only)")
    Common.add_argument("--concurrency", dest="Concurrency", type=int, default=Cfg.Threads)
    Common.add_argument("--dns-workers", dest="DnsWorkers", type=int, default=Cfg.DnsThreads)
    Common.add_argument("--resolvers", dest="Resolvers", default="")
    Common.add_argument("--state", dest="StatePath", default="subrecon_state.json")
    Common.add_argument("--audit-file", dest="AuditPath", default="subrecon_audit.jsonl")
    Common.add_argument("--report", dest="ReportPath", default="report.txt")
    Common.add_argument("--json", dest="JsonOut")
    Common.add_argument("-i", "--interactive", dest="Interactive", action="store_true")
    Common.add_argument("--ascii", dest="Ascii", action="store_true")
    Common.add_argument("--no-color", dest="NoColor", action="store_true")
    Common.add_argument("-v", "--verbose", dest="Verbose", action="count", default=1)
    Common.add_argument("-q", "--quiet", dest="Quiet", action="store_true")
    P = argparse.ArgumentParser(
        prog="subrecon", description="Subrecon, scope locked subdomain recon + triage (no keys, no database)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="examples:\n"
               "  subrecon.py                              (no args -> menu)\n"
               "  subrecon.py discover example.com\n"
               "  subrecon.py discover example.com --active --brute\n"
               "  subrecon.py discover targets.txt         (exact hosts, no subdomains)\n"
               "  subrecon.py discover example.com -v      (live per-host output)\n"
               "  subrecon.py mark wazuh.example.com --status tested-clean\n"
               "  subrecon.py diff\n"
               "  subrecon.py doctor\n")
    Sub = P.add_subparsers(dest="Command")
    Sub.add_parser("discover", parents=[Common], help="run discovery + enrichment + triage")
    Sub.add_parser("wizard", parents=[Common], help="guided setup + run")
    M = Sub.add_parser("mark", help="set a host's testing status")
    M.add_argument("Host", help="hostname to mark")
    M.add_argument("--status", dest="Status", required=True,
                   choices=["untested", "testing", "tested-clean", "reported"])
    M.add_argument("--note", dest="Note", default="")
    M.add_argument("--state", dest="StatePath", default="subrecon_state.json")
    M.add_argument("--ascii", dest="Ascii", action="store_true")
    M.add_argument("--no-color", dest="NoColor", action="store_true")
    for Name, Help in (("report", "re-render report.txt from state, offline"),
                       ("diff", "latest run vs previous snapshot"),
                       ("doctor", "self-diagnose this device")):
        S = Sub.add_parser(Name, help=Help)
        S.add_argument("--state", dest="StatePath", default="subrecon_state.json")
        S.add_argument("--report", dest="ReportPath", default="report.txt")
        S.add_argument("--ascii", dest="Ascii", action="store_true")
        S.add_argument("--no-color", dest="NoColor", action="store_true")
        S.add_argument("-v", "--verbose", dest="Verbose", action="count", default=1)
        S.add_argument("-q", "--quiet", dest="Quiet", action="store_true")
    return P


def Main():
    Args = BuildParser().parse_args()
    ReconfigureStdio()
    EnableAnsi()
    Enc = (getattr(sys.stdout, "encoding", "") or "").lower()
    Cfg.Ascii = getattr(Args, "Ascii", False) or os.environ.get("TERM") == "dumb" or Enc in ("ascii", "ansi_x3.4-1968", "us-ascii")
    Cfg.Color = not getattr(Args, "NoColor", False) and not os.environ.get("NO_COLOR") and (sys.stdout.isatty() or os.environ.get("FORCE_COLOR"))
    Cfg.Verbose = 0 if getattr(Args, "Quiet", False) else getattr(Args, "Verbose", 1)
    Cfg.Threads = max(1, min(64, getattr(Args, "Concurrency", 6)))
    Cfg.DnsThreads = max(1, min(64, getattr(Args, "DnsWorkers", 16)))
    ShowBanner()
    Cmd = getattr(Args, "Command", None)
    if not Cmd:
        if sys.stdin.isatty():
            Launcher()
        else:
            BuildParser().print_help()
        return
    if Cmd == "wizard":
        Discover(PromptConfig(Args, Wizard=True))
    elif Cmd == "discover":
        if getattr(Args, "Target", None) and not Args.ScopeFile:
            try:
                Args.ScopeFile = BuildScopePath(Args.Target)
            except ValueError as E:
                Die(str(E))
        Discover(PromptConfig(Args, Wizard=False) if Args.Interactive else Args)
    elif Cmd == "mark":
        CmdMark(Args)
    elif Cmd == "report":
        State_ = LoadState(Args.StatePath)
        if not State_.get("Hosts"):
            Die("State has no hosts yet, run discover first")
        RenderReport(State_, Args.ReportPath)
        Good(f"report written to {Args.ReportPath}")
    elif Cmd == "diff":
        CmdDiff(Args)
    elif Cmd == "doctor":
        Doctor(Args)


if __name__ == "__main__":
    try:
        Main()
    except KeyboardInterrupt:
        print()
        Fail("interrupted")
        sys.exit(130)

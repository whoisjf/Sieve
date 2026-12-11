# sieve

Scope locked subdomain recon and triage.

- Keyless & public sources only
- Its passive by default, active probes require `--active`
- Plain text state, report, and audit files
- Runs on Linux, macOS, Windows, and Termux

## Install

Python 3.8+ required.

```bash
git clone https://github.com/whoisjf/Sieve/
cd Sieve
pip install -r requirements.txt
```

## Run

```bash
python sieve.py
```

No arguments open the menu,

```txt
1  Scan
2  Wizard
3  Parameters
4  Doctor
5  Quit
```

Direct usage:

```bash
python sieve.py discover example.com
python sieve.py discover targets.txt
python sieve.py discover example.com --brute
python sieve.py discover example.com --active
python sieve.py discover example.com --no-enrich
python sieve.py discover example.com -v
```

## Input behavior

| Input | Behavior |
|---|---|
| `example.com` | scans the domain and enumerates subdomains |
| `targets.txt` | scans only the exact hosts listed in the file |
| `https://example.com/path` | normalized to `example.com` |
| IP literal | rejected |

A target file is a list, not a seed. sieve does not enumerate subdomains from file input.

## Scope file

One rule per line. `#` comments are ignored. Exclusions win.

| Rule | Meaning |
|---|---|
| `example.com` | apex and all subdomains |
| `*.example.com` | subdomains only |
| `=login.example.com` | exact host only |
| `!billing.example.com` | exclude host and its subdomains |
| `!*.corp.example.com` | exclude corp subdomains, keep the apex |

Example:

```txt
example.com
*.corp.example.com
=login.example.com
!billing.example.com
```

Invalid scope rules fail closed.

## What it does

1. Collects names from keyless public sources
2. Resolves A / AAAA records and CNAME chains
3. Flags dangling CNAMEs and takeover candidates
4. Probes HTTP/TLS on live hosts
5. Fingerprints common self-hosted software
6. Scores hosts with explicit reasons
7. Groups shared infrastructure
8. Writes a triage report and plain-text state

Sources:

- CertSpotter
- Wayback CDX
- OTX passive DNS
- HackerTarget
- urlscan

No API keys required.

## Output

Default files:

| File | Purpose |
|---|---|
| `report.txt` | human-readable triage report |
| `sieve_state.json` | host state and testing progress |
| `sieve_state.json.prev` | previous snapshot for `diff` |
| `sieve_audit.jsonl` | outbound request audit log |

Report sections:

```txt
Overview
START HERE
CRITICAL
NOTABLE TARGETS
INFRASTRUCTURE CLUSTERS
EVERYTHING ELSE
ALREADY COVERED
HOUSEKEEPING
```

Use `-v` for per-host live output. Default output is compact.

## Commands

```bash
python sieve.py discover example.com
python sieve.py discover targets.txt
python sieve.py wizard
python sieve.py mark <host> --status <status> [--note "..."]
python sieve.py report
python sieve.py diff
python sieve.py doctor
```

Statuses:

```txt
untested
testing
tested-clean
reported
```

Example:

```bash
python sieve.py mark wazuh.example.com --status tested-clean --note "default creds failed"
python sieve.py report
```

Hosts marked `tested-clean` or `reported` move out of the main triage list.

## Useful flags

| Flag | Purpose |
|---|---|
| `--active` | enable AXFR attempts |
| `--brute` | enable subdomain brute force |
| `--wordlist FILE` | custom brute-force wordlist |
| `--no-permute` | skip sibling-name generation |
| `--no-enrich` | skip HTTP/TLS enrichment |
| `--concurrency N` | HTTP worker count |
| `--dns-workers N` | DNS worker count |
| `--resolvers LIST` | custom DNS resolvers |
| `--state FILE` | custom state path |
| `--report FILE` | custom report path |
| `--json FILE` | JSON export |
| `--audit-file FILE` | custom audit path |
| `-i` | field prompts |
| `-v` | verbose output |
| `-q` | quiet output |
| `--ascii` | ASCII-only output |
| `--no-color` | disable color |

## Notes

- Takeover flags are candidates, not confirmed findings.
- Software fingerprints are classification only.
- Scores are transparent heuristics with reasons, not ML.
- CDN/WAF hints are header based.
- OTX may block scripted clients, sieve skips it for the run and continues.

# The bundle contract

A bundle is an application of its own that runs on ELI's core: ELI Legal and ELI VR are bundles,
and anyone can write one. ELI finds a bundle in one of two ways:

- **In process.** A Python package installed in ELI's environment advertises itself in the
  `eli.bundles` entry-point group. The entry point gives the description, or a function returning
  it, and `launch` names the function ELI calls.
- **Its own program.** An installed application writes its description, with a `command`, as
  `<id>.json` in the `bundles` folder of ELI's data.

## Contract 2

| Field | Required | Meaning |
|---|---|---|
| `contract` | yes | `2` |
| `id` | yes | 1-48 lowercase letters, digits, `-` or `_` |
| `title` | | What people see. Defaults to the id |
| `version` | yes | The bundle's own version |
| `summary`, `icon`, `publisher` | | Shown in ELI |
| `edition` | | The ELI Product that licenses it. Defaults to the id |
| `launch` | one of | In process: `module:function`, called as `launch(argv, *, host)` |
| `command` | one of | Its own program: the command line that starts it |
| `needs` | | `["server"]` if it reaches ELI over ELI's local server |
| `core` | yes | The ELI versions it runs on: `{"min": "3.0", "below": "4"}` or `">=3.0,<4"` |
| `capabilities` | | What it uses from ELI (below) |
| `data.folder` | yes | The folder its data lives in |
| `upgrade.data_version` | | The format of its data, from 1 |
| `upgrade.migrates_from` | | The oldest data format this release can upgrade |

### The core range

`min` and `max` are inclusive and `below` is exclusive. As a string, the range is a comma-separated
list of `>=`, `>`, `<=`, `<`, `==` and `==3.0.*`. ELI refuses to start a bundle outside its range,
and says which ELI it needs. Edition manifests sometimes give the same range as `requires_core`,
which is read as well.

### Capabilities

| Capability | Means |
|---|---|
| `model.generate` | Uses the model ELI has loaded (in process) |
| `settings.read` | Reads ELI's settings |
| `server.chat` | Talks to ELI over its local server |
| `server.speech_in` | Sends speech to ELI to transcribe |
| `server.speech_out` | Asks ELI to speak |
| `server.world_feed` | Follows ELI's world feed |

A bundle may name a capability this list doesn't have. That gets a warning, not a refusal, so a
bundle written for a newer ELI still loads on an older one, which ignores what it doesn't offer.

### Data

A bundle keeps its data in a folder of its own and never in ELI's. It reaches ELI's memory, model
and speech only through the capabilities above.

When a release changes its data format, it raises `data_version`. `migrates_from` is the oldest
format it can still upgrade in place. Data older than that needs an intermediate release first,
and data newer than `data_version` was written by a newer release. `Bundle.can_upgrade_from()`
says which case applies.

## Contract 1

What ELI v3 read first: `id`, `title`, `summary`, `version`, `edition`, `icon`, `launch` or
`command`, and `needs`. Contract 1 descriptions still load. They get a warning, because they don't
say which cores they run on or where their data lives.

## Licensing

An official bundle (its `edition` or its `id` is an ELI Product) starts only with a licence that
covers it; see [keys.md](keys.md). Another publisher's bundle is licensed by its publisher, and ELI
asks for no key of its own.

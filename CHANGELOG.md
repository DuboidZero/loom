# Changelog

All notable changes to Loom are documented here.
This file is automatically updated by [Release Please](https://github.com/googleapis/release-please) using [Conventional Commits](https://www.conventionalcommits.org/).

---

<!-- RELEASE-PLEASE-START -->
<!-- New versions will be prepended above this line by Release Please -->
<!-- RELEASE-PLEASE-END -->

---

## Historical Changelog (pre-automation)

The following entries were written manually before automated changelogs were introduced.

## [5.2.0](https://github.com/DuboidZero/loom/compare/loom-v5.1.1...loom-v5.2.0) (2026-12-27)


### Features

* add a purge graph cache button to the settings ([5cbf506](https://github.com/DuboidZero/loom/commit/5cbf50697a8166ff868751843a2a18a91e9d97e2))
* add a relationships filter to show or hide the lines between things that call each other ([5cbf506](https://github.com/DuboidZero/loom/commit/5cbf50697a8166ff868751843a2a18a91e9d97e2))
* buttons that stay on screen work as toggles ([5a2d749](https://github.com/DuboidZero/loom/commit/5a2d74980745cacf53c08b5ce2208d53ff5b5285))
* fit the call graph to the screen, with even rows and room for the side panel ([5cbf506](https://github.com/DuboidZero/loom/commit/5cbf50697a8166ff868751843a2a18a91e9d97e2))
* link calls to the right function by class, file and scope, and skip ambiguous ones instead of guessing ([5cbf506](https://github.com/DuboidZero/loom/commit/5cbf50697a8166ff868751843a2a18a91e9d97e2))
* list only the node types a project has in the filters, with properties and constants hidden at first ([5cbf506](https://github.com/DuboidZero/loom/commit/5cbf50697a8166ff868751843a2a18a91e9d97e2))
* nest methods and members under their class, struct, enum or namespace in the graph and the sidebar ([5cbf506](https://github.com/DuboidZero/loom/commit/5cbf50697a8166ff868751843a2a18a91e9d97e2))
* offer to start Ollama from the AI chat, or explain how to install it and the model ([5cbf506](https://github.com/DuboidZero/loom/commit/5cbf50697a8166ff868751843a2a18a91e9d97e2))
* parse 15 languages with tree-sitter instead of regex, for far more accurate graphs ([5cbf506](https://github.com/DuboidZero/loom/commit/5cbf50697a8166ff868751843a2a18a91e9d97e2))
* press Escape to step out from a method to its class, its file and the overview ([e8e5dee](https://github.com/DuboidZero/loom/commit/e8e5dee761f99d11444d4b3b90b34ac7ea4f2d4d))
* remove the git status overlay ([2234ca4](https://github.com/DuboidZero/loom/commit/2234ca484619f1e396ec18f02a10d45cd6f31a7f))
* show details such as static, async, constructor and decorators in the node inspector ([e8e5dee](https://github.com/DuboidZero/loom/commit/e8e5dee761f99d11444d4b3b90b34ac7ea4f2d4d))
* show methods, properties, enums, types, constants, macros, components and extensions as their own node types, each with its own colour ([5cbf506](https://github.com/DuboidZero/loom/commit/5cbf50697a8166ff868751843a2a18a91e9d97e2))
* space nodes evenly on rings, without gaps when types or languages are filtered out ([5cbf506](https://github.com/DuboidZero/loom/commit/5cbf50697a8166ff868751843a2a18a91e9d97e2))


### Bug Fixes

* a JSON export of marked files holds what is declared in them ([2d0e1fe](https://github.com/DuboidZero/loom/commit/2d0e1fe49ec5884f133d169dca0589474b26ce4f))
* Cancel works when Loom asks whether to show a large cycle ([2d0e1fe](https://github.com/DuboidZero/loom/commit/2d0e1fe49ec5884f133d169dca0589474b26ce4f))
* closing the source viewer no longer reports an error ([2d0e1fe](https://github.com/DuboidZero/loom/commit/2d0e1fe49ec5884f133d169dca0589474b26ce4f))
* Escape closes the dialog for cloning from GitHub ([2d0e1fe](https://github.com/DuboidZero/loom/commit/2d0e1fe49ec5884f133d169dca0589474b26ce4f))
* install the AI model that Loom actually uses ([5cbf506](https://github.com/DuboidZero/loom/commit/5cbf50697a8166ff868751843a2a18a91e9d97e2))
* keep cached graphs when a workspace is closed ([5cbf506](https://github.com/DuboidZero/loom/commit/5cbf50697a8166ff868751843a2a18a91e9d97e2))
* make Escape close one thing at a time ([a659954](https://github.com/DuboidZero/loom/commit/a65995478d1ff6f8166eb22e2579b9491db6d51f))
* make the lines between a file and its contents visible ([5cbf506](https://github.com/DuboidZero/loom/commit/5cbf50697a8166ff868751843a2a18a91e9d97e2))
* Ollama setup screen ([2d0e1fe](https://github.com/DuboidZero/loom/commit/2d0e1fe49ec5884f133d169dca0589474b26ce4f))
* require the exact AI model at setup, and allow an hour to download it on slow connections ([e8e5dee](https://github.com/DuboidZero/loom/commit/e8e5dee761f99d11444d4b3b90b34ac7ea4f2d4d))
* restart Ollama properly from the settings ([e8e5dee](https://github.com/DuboidZero/loom/commit/e8e5dee761f99d11444d4b3b90b34ac7ea4f2d4d))
* save exported graphs to the chosen file ([e8e5dee](https://github.com/DuboidZero/loom/commit/e8e5dee761f99d11444d4b3b90b34ac7ea4f2d4d))
* say so when a repository folder no longer exists ([2d0e1fe](https://github.com/DuboidZero/loom/commit/2d0e1fe49ec5884f133d169dca0589474b26ce4f))
* show AI chat errors instead of an empty reply ([5cbf506](https://github.com/DuboidZero/loom/commit/5cbf50697a8166ff868751843a2a18a91e9d97e2))
* show settings above everything else ([5a2d749](https://github.com/DuboidZero/loom/commit/5a2d74980745cacf53c08b5ce2208d53ff5b5285))
* show the file, depth and source of the selected function in the call graph ([5cbf506](https://github.com/DuboidZero/loom/commit/5cbf50697a8166ff868751843a2a18a91e9d97e2))
* show the source of every language in its own colors ([2d0e1fe](https://github.com/DuboidZero/loom/commit/2d0e1fe49ec5884f133d169dca0589474b26ce4f))
* start from source with Rust 1.101 ([131c3b3](https://github.com/DuboidZero/loom/commit/131c3b3abbf1af955a79e1602925314a74055f33))
* stop nodes from staying on screen after clearing the graph, closes [#1](https://github.com/DuboidZero/loom/issues/1) ([5cbf506](https://github.com/DuboidZero/loom/commit/5cbf50697a8166ff868751843a2a18a91e9d97e2))
* stop the AI model too when Loom closes, instead of leaving it in graphics memory ([e8e5dee](https://github.com/DuboidZero/loom/commit/e8e5dee761f99d11444d4b3b90b34ac7ea4f2d4d))
* stop the backend when Loom closes, and move it from port 8000 to 17845 ([e8e5dee](https://github.com/DuboidZero/loom/commit/e8e5dee761f99d11444d4b3b90b34ac7ea4f2d4d))
* SVG exports open again when names contain &lt; or & ([2d0e1fe](https://github.com/DuboidZero/loom/commit/2d0e1fe49ec5884f133d169dca0589474b26ce4f))
* wait for the backend at startup instead of showing "Load failed" ([e8e5dee](https://github.com/DuboidZero/loom/commit/e8e5dee761f99d11444d4b3b90b34ac7ea4f2d4d))
* work without internet, by shipping the graph label font and the source viewer ([e8e5dee](https://github.com/DuboidZero/loom/commit/e8e5dee761f99d11444d4b3b90b34ac7ea4f2d4d))


### Performance

* draw the graph at full speed when running from source on Linux ([e8e5dee](https://github.com/DuboidZero/loom/commit/e8e5dee761f99d11444d4b3b90b34ac7ea4f2d4d))
* lay out large projects in milliseconds instead of seconds ([5cbf506](https://github.com/DuboidZero/loom/commit/5cbf50697a8166ff868751843a2a18a91e9d97e2))


### Documentation

* describe the new parsers and how to add a language ([5cbf506](https://github.com/DuboidZero/loom/commit/5cbf50697a8166ff868751843a2a18a91e9d97e2))


### Chores

* remove the doubled heading marks from the generated changelog ([5cbf506](https://github.com/DuboidZero/loom/commit/5cbf50697a8166ff868751843a2a18a91e9d97e2))

## [5.1.1](https://github.com/DuboidZero/loom/compare/loom-v5.1.0...loom-v5.1.1) (2026-12-27)


### ### Features

* accept API requests only from the Loom app ([a26db66](https://github.com/DuboidZero/loom/commit/a26db66731f1ccab53c6de0ab18ff9c34b53227f))
* limit scanned repositories to allowed folders (extend with LOOM_ALLOWED_ROOTS) ([a26db66](https://github.com/DuboidZero/loom/commit/a26db66731f1ccab53c6de0ab18ff9c34b53227f))

## [5.1.0](https://github.com/DuboidZero/loom/compare/loom-v5.0.0...loom-v5.1.0) (2026-10-08)


### ### Features

* add AI chat, source viewer, Linux support, and repository-aware context ([ed4ecba](https://github.com/DuboidZero/loom/commit/ed4ecba40a4667ac15e3c0248c4a50b95ec02cf8))
* lord save my github actions [#3](https://github.com/DuboidZero/loom/issues/3) ([ed8b9d2](https://github.com/DuboidZero/loom/commit/ed8b9d29359e45de85406d4e184258368717e7b9))

### v0.4.0 and prior

#### 🚀 Added

##### AI Chat

* Added an integrated AI chat assistant for repository-aware code analysis.
* Supports conversational questions about functions, architecture, bugs, implementation details, and design decisions.
* Added automatic conversation routing between technical analysis and casual conversation.

##### Source Viewer

* Added an integrated source code viewer.
* View the complete implementation of any selected node directly inside Loom.
* Syntax highlighting based on file language.

##### Repository-Aware AI Context

The AI now receives significantly richer repository context when answering questions.

Added support for:

* Selected node source code.
* Up to **3 caller function bodies**.
* Direct callee function body.
* Call graph relationships.
* File metadata.
* Git status context.
* Current conversation history.

This allows the assistant to reason about **how code is actually used**, rather than analyzing functions in isolation.

---

#### ✨ Improved

##### AI Analysis Quality

* Introduced evidence-based reasoning principles.
* Improved architectural explanations.
* Improved implementation walkthroughs.
* Improved execution tracing.
* Improved variable state tracking during simulations.
* Improved bug analysis with stronger evidence requirements.
* Improved confidence reporting.
* Reduced unsupported assumptions.

##### Conversation Experience

* AI now distinguishes between code analysis, bug investigation, architecture discussion, and casual conversation.
* Natural conversations no longer force analysis formatting.

##### Context Management

* Added automatic chat history trimming.
* Reduced prompt size for long conversations.
* Improved response speed for local models.

##### Internal Prompting

* Refactored system prompt generation.
* Simplified prompt assembly.
* Improved maintainability of prompt logic.
* Reduced prompt duplication across analysis modes.

---

#### 🐧 Platform Support

##### Linux

* Added Linux support. Currently tested on Arch Linux.

---

#### 🛠 Internal

* Refactored AI context construction.
* Improved repository context injection.
* Added caller/callee prioritization.
* Simplified chat backend architecture.
* General cleanup and internal improvements.

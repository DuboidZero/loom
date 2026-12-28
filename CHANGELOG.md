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

## [5.3.1](https://github.com/DuboidZero/loom/compare/loom-v5.3.0...loom-v5.3.1) (2026-12-28)


### Bug Fixes

* say in plain words why Git could not be downloaded ([709c3d6](https://github.com/DuboidZero/loom/commit/709c3d697a21d4c0196a213a77d93d9ff67e8ce1))
* security updates for the code viewer and other packages ([69daf43](https://github.com/DuboidZero/loom/commit/69daf433f94a448fc4d08a3c334946d16f54ebdd))
* security updates, and plain words when Git cannot be downloaded ([710d42b](https://github.com/DuboidZero/loom/commit/710d42b17ede7e45f3b03008e4c88fe3b2360cdc))

## [5.3.0](https://github.com/DuboidZero/loom/compare/loom-v5.2.0...loom-v5.3.0) (2026-12-28)


### Features

* analyse a node only when asked, and act on answers in the chat ([2734611](https://github.com/DuboidZero/loom/commit/2734611e604448f0fb5f47d9e8ff7b49ef904130))
* answer questions about whole files ([eff624e](https://github.com/DuboidZero/loom/commit/eff624e05b63a557c9e70acda9466b22e7dd8272))
* base AI answers on the call graph, and never cut code silently ([7ea512b](https://github.com/DuboidZero/loom/commit/7ea512befb2ac485aec60edea52172f302be3f87))
* clone on Windows computers without Git, with the newest one from its makers ([fa01a73](https://github.com/DuboidZero/loom/commit/fa01a7353f70c96b0da75666fd6d7ecddb5b7d12))
* copy AI answers, answer again, and switch between a short and a detailed one ([eff624e](https://github.com/DuboidZero/loom/commit/eff624e05b63a557c9e70acda9466b22e7dd8272))
* faster scans, a smooth graph for large repositories, and direct AI answers ([eff624e](https://github.com/DuboidZero/loom/commit/eff624e05b63a557c9e70acda9466b22e7dd8272))
* faster scans, a smooth graph for large repositories, and direct AI answers (5.3.0) ([af719f2](https://github.com/DuboidZero/loom/commit/af719f296636442b0b0488ab572dcd9631010f9c))
* leave out files that Git ignores, and minified code ([391847d](https://github.com/DuboidZero/loom/commit/391847dc7c4b70c472c42113b4c02030f3dd1d35))
* offer to start Ollama in the side panel too ([9f50d56](https://github.com/DuboidZero/loom/commit/9f50d56ca7bcfa5c91de20af33576297aaff08f8))
* save AI explanations, so each is only written once ([02e0dc7](https://github.com/DuboidZero/loom/commit/02e0dc7a5043932b75647778725165e86dadda26))
* say how many lines were left out when code is too long for the AI model ([eff624e](https://github.com/DuboidZero/loom/commit/eff624e05b63a557c9e70acda9466b22e7dd8272))
* short, direct AI answers, with more detail on request ([6fae80c](https://github.com/DuboidZero/loom/commit/6fae80ce2112b48a9c26407835b3f4f01d5a7e03))
* show in the menu bar when an update is ready, and turn updates off in the settings ([a2269ff](https://github.com/DuboidZero/loom/commit/a2269ff0e0e8eff68f67b0bca7d11d5399b6b4ed))
* show the order of calls above AI answers about a flow, with a click to open each function ([eff624e](https://github.com/DuboidZero/loom/commit/eff624e05b63a557c9e70acda9466b22e7dd8272))
* update automatically, by installing new versions when Loom closes ([a2269ff](https://github.com/DuboidZero/loom/commit/a2269ff0e0e8eff68f67b0bca7d11d5399b6b4ed))


### Bug Fixes

* answer about the selected code, and give more detail when asked ([505a44f](https://github.com/DuboidZero/loom/commit/505a44fa16993d3ec504ec9b5f0ce4a17bb34e21))
* close the backend without delay on Windows when Ollama is off ([2e4d1bd](https://github.com/DuboidZero/loom/commit/2e4d1bdf511ea1121999917e6d042abadde46083))
* do not install Git for the whole computer when Loom starts ([fa01a73](https://github.com/DuboidZero/loom/commit/fa01a7353f70c96b0da75666fd6d7ecddb5b7d12))
* explain what code is for, instead of retelling it ([a67e042](https://github.com/DuboidZero/loom/commit/a67e04278ced25dd7dbf8d60b31af1db2c5c0908))
* find an Ollama that was installed while Loom was running ([4a5ff3b](https://github.com/DuboidZero/loom/commit/4a5ff3bec827019ae9c76c4aa352d9a3ef8cd4ad))
* install Ollama also when Loom was started from PowerShell 7 ([e22f55f](https://github.com/DuboidZero/loom/commit/e22f55f1c0a4611241cc81cc4f82a962eea3f5d8))
* install Ollama on Windows without waiting forever, and show how far it is ([c35d183](https://github.com/DuboidZero/loom/commit/c35d183a95c7e6b20cebd13b6cea6a7ce12a576e))
* let the AI read code of up to about 50,000 characters ([386d80c](https://github.com/DuboidZero/loom/commit/386d80ce94aad7449f3298f3a6f2aa86e7a8b4f6))
* let Windows users skip the AI setup, instead of closing Loom ([c35d183](https://github.com/DuboidZero/loom/commit/c35d183a95c7e6b20cebd13b6cea6a7ce12a576e))
* list the calls of a function in the order they are made, instead of by name ([eff624e](https://github.com/DuboidZero/loom/commit/eff624e05b63a557c9e70acda9466b22e7dd8272))
* reopening a very large repository no longer sends more calls than the window can hold ([eff624e](https://github.com/DuboidZero/loom/commit/eff624e05b63a557c9e70acda9466b22e7dd8272))
* say so when GitHub refuses the Git download for too many requests ([d3fd5ee](https://github.com/DuboidZero/loom/commit/d3fd5eeb9c06c2419c4276358c688063b9e4ff8d))
* say why Git could not be downloaded ([b38c80f](https://github.com/DuboidZero/loom/commit/b38c80f60a12e01da4b65d8de37fcfd6aeabc275))
* start on computers without Git ([ecc614a](https://github.com/DuboidZero/loom/commit/ecc614a3ae460dcb311484c0fedfe4a37fd6f608))
* stop the AI from working on nodes that were only clicked past ([eff624e](https://github.com/DuboidZero/loom/commit/eff624e05b63a557c9e70acda9466b22e7dd8272))
* stop the backend on Windows when Loom is closed early or crashes ([4a5ff3b](https://github.com/DuboidZero/loom/commit/4a5ff3bec827019ae9c76c4aa352d9a3ef8cd4ad))
* try again when the connection fails while fetching Git ([0c59710](https://github.com/DuboidZero/loom/commit/0c59710739f4aaeaf3b93c81f87454d0c9b55bc6))
* wait until the backend has stopped before Loom opens again ([a2269ff](https://github.com/DuboidZero/loom/commit/a2269ff0e0e8eff68f67b0bca7d11d5399b6b4ed))


### Performance

* do not move the camera over an empty graph ([0803099](https://github.com/DuboidZero/loom/commit/0803099e74c7f4270bfb88401af04a4747421ab5))
* draw large graphs in two calls instead of thousands ([e1eb76f](https://github.com/DuboidZero/loom/commit/e1eb76fb76885825f43cfd372ae7a7e06c4f57d5))
* draw nothing while the graph is still empty ([28d7804](https://github.com/DuboidZero/loom/commit/28d78046a9d5cd578ae0d58be01e8b37fbd30e18))
* keep the AI model loaded while a workspace is open ([a1baf62](https://github.com/DuboidZero/loom/commit/a1baf624a97b04376c0605441d02cf79f1306909))
* link calls three times as fast in large repositories ([591aa46](https://github.com/DuboidZero/loom/commit/591aa46c83e091c2b94d9e831e7d7a642abdab57))
* parse the largest files first ([f08f055](https://github.com/DuboidZero/loom/commit/f08f0550b8ae22ecd21433d711fa21e9eb938387))
* render only the sidebar rows a selection concerns ([7ac7332](https://github.com/DuboidZero/loom/commit/7ac733272ce9c7cb590c667737223bdcba9f98f7))
* send scans without checking every value ([23a5e3e](https://github.com/DuboidZero/loom/commit/23a5e3eca771dce4283d81ab3faadc0e57de945f))
* send the window only the data it uses ([67ad4a9](https://github.com/DuboidZero/loom/commit/67ad4a966096c23905e17af17f49bbe282b4265e))
* show the first AI answer without waiting for an analysis nobody asked for ([eff624e](https://github.com/DuboidZero/loom/commit/eff624e05b63a557c9e70acda9466b22e7dd8272))
* start workers only when they pay off ([b7c2166](https://github.com/DuboidZero/loom/commit/b7c2166292baa33956e5e2994d7f92b88985abbc))
* stop rendering the sidebar and main graph on every key ([fa27e3d](https://github.com/DuboidZero/loom/commit/fa27e3dcff559514f5b9d56942cb524ac2429657))
* write the graph cache after answering ([88d6440](https://github.com/DuboidZero/loom/commit/88d64403d17633d8162e12212c45548e1284abb4))


### Documentation

* install instructions that fit every version ([d96a54a](https://github.com/DuboidZero/loom/commit/d96a54afa3967e4bf2ae1662d04f3121336e67e3))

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

# Playframework GitHub integration

[![Twitter Follow](https://img.shields.io/twitter/follow/playframework?label=follow&style=flat&logo=twitter&color=brightgreen)](https://twitter.com/playframework)
[![Discord](https://img.shields.io/discord/931647755942776882?logo=discord&logoColor=white)](https://discord.gg/g5s2vtZ4Fa)
[![GitHub Discussions](https://img.shields.io/github/discussions/playframework/playframework?&logo=github&color=brightgreen)](https://github.com/playframework/playframework/discussions)
[![StackOverflow](https://img.shields.io/static/v1?label=stackoverflow&logo=stackoverflow&logoColor=fe7a16&color=brightgreen&message=playframework)](https://stackoverflow.com/tags/playframework)
[![YouTube](https://img.shields.io/youtube/channel/views/UCRp6QDm5SDjbIuisUpxV9cg?label=watch&logo=youtube&style=flat&color=brightgreen&logoColor=ff0000)](https://www.youtube.com/channel/UCRp6QDm5SDjbIuisUpxV9cg)
[![Twitch Status](https://img.shields.io/twitch/status/playframework?logo=twitch&logoColor=white&color=brightgreen&label=live%20stream)](https://www.twitch.tv/playframework)
[![OpenCollective](https://img.shields.io/opencollective/all/playframework?label=financial%20contributors&logo=open-collective)](https://opencollective.com/playframework)

[![Repository size](https://img.shields.io/github/repo-size/playframework/.github.svg?logo=git)](https://github.com/playframework/.github)
[![Scala Steward badge](https://img.shields.io/badge/Scala_Steward-helping-blue.svg?style=flat&logo=data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAA4AAAAQCAMAAAARSr4IAAAAVFBMVEUAAACHjojlOy5NWlrKzcYRKjGFjIbp293YycuLa3pYY2LSqql4f3pCUFTgSjNodYRmcXUsPD/NTTbjRS+2jomhgnzNc223cGvZS0HaSD0XLjbaSjElhIr+AAAAAXRSTlMAQObYZgAAAHlJREFUCNdNyosOwyAIhWHAQS1Vt7a77/3fcxxdmv0xwmckutAR1nkm4ggbyEcg/wWmlGLDAA3oL50xi6fk5ffZ3E2E3QfZDCcCN2YtbEWZt+Drc6u6rlqv7Uk0LdKqqr5rk2UCRXOk0vmQKGfc94nOJyQjouF9H/wCc9gECEYfONoAAAAASUVORK5CYII=)](https://scala-steward.org)
[![Mergify Status](https://img.shields.io/endpoint.svg?url=https://api.mergify.com/v1/badges/playframework/.github&style=flat)](https://mergify.com)

This repository contains a few configurations of GitHub features. For example a [Reusing workflows](https://docs.github.com/en/actions/using-workflows/reusing-workflows) or 
[Starter workflows](https://docs.github.com/en/actions/using-workflows/creating-starter-workflows-for-your-organization) as [GitHub Actions](https://docs.github.com/en/actions) features.  

## GitHub Actions Reusing Workflows

* [Universal CMD task](#universal-cmd-task)
* [Clean up Actions caches](#clean-up-actions-caches)
* [Submit dependency graphs](#submit-dependency-graphs)
* [Publishing to Sonatype](#publishing-to-sonatype)
* [Validate Binary Compatibility](#validate-binary-compatibility)
* [Validate Gradle Wrapper](#validate-gradle-wrapper)
* [Mark Pull Request as Ready To Merge](#mark-pull-request-as-ready-to-merge)
* [Generate documentation with Antora](#generate-documentation-with-antora)

The command, binary compatibility and dependency graph workflows use these default dependency repositories for Coursier and sbt, in order. The publishing workflow uses them for Coursier and the optional sbt prefetch step.

1. Local Ivy (`~/.ivy2/local`).
2. [Google's Maven Central mirror](https://docs.cloud.google.com/docs/buildpacks/java#google-cloud-hosted-maven-central-mirror).
3. Maven Central directly, using the default `https://repo1.maven.org/maven2/` endpoint.

Coursier uses its built-in `gcs` and `central` repositories. sbt uses the same default Central URL explicitly, because its built-in `maven-central` entry would be reordered ahead of Google. Google is the only additional default repository.

Coursier setup receives the explicit list through `customRepositories` with `disableDefaultRepos: true`. `COURSIER_REPOSITORIES` supplies the same defaults to later Coursier commands. No replacement mirror mappings are installed. App descriptors can add their own repositories. Coursier setup installs no apps (`apps: ""`): its default, `sbtn`, looks up sbt's latest version on Maven Central whatever the repository list, and the builds don't use it.

Maven Central is a fallback for module metadata, not for individual downloads. When Google cannot provide a module's POM, for example because a new release has not reached the mirror yet, resolution falls back to Central. Once Google has served a POM, that module's JARs are downloaded from Google as well, so a failed JAR download is not retried against Central. Google's version listings (`maven-metadata.xml`) can also lag behind Central. Exact versions are unaffected, but version ranges, `latest.release` and `latest.stable` are resolved from the first repository that answers, so they can select an older version until the mirror catches up. `latest.integration` compares all repositories.

When a host answers with HTTP 429, Coursier 2.1.25 and later, used by `cs` and sbt 2, pause before asking it again, with pauses doubling from 1 second up to 1 minute. It gives up on a file instead of starting a pause that would take its total beyond `COURSIER_MAX_THROTTLE_WAIT`, and then tries the next repository for module metadata. The command, binary compatibility and dependency graph workflows allow 10 seconds, that is pauses of 1, 2 and 4 seconds, as what they still ask Central for is mostly found elsewhere. Snapshot versions are never on Central, but are looked up there before the snapshot repositories that builds declare. sbt up to 2.1.2 and 1.13.1 also looks up everything for plugin builds (`project/`) on Central before Google. The publishing workflow allows 10 seconds during prefetch and 10 minutes per file during the publishing command. sbt 1 releases up to 1.13.1 bundle an older Coursier, which doesn't wait on HTTP 429 at all.

Coursier looks for a module in its cache under every repository before downloading it from any of them, and then downloads the module's missing files from the repository its cached POM came from. A module cached from Central, for example by an older cache, would therefore keep downloading from Central. After restoring the Coursier cache, all four workflows therefore hard-link cached files between the Central and Google cache paths, as both hosts serve identical files. Files from Google are linked for Central. If prefetch fails, Publish checks the downloaded files against their SHA-1 sidecars before sharing them. Files cached from Central are linked for Google only if Central published them more than a week ago (Coursier dates cached files with the server's `Last-Modified` header), as Google may not have mirrored newer releases yet: their missing files would then be requested from Google, without falling back to Central. Coursier's markers for files that were not found, and version listings (`maven-metadata.xml`), are never linked, as they differ between both hosts.

For sbt, the command, binary compatibility and dependency graph workflows generate a repositories file under `RUNNER_TEMP` and pass its location through `JAVA_TOOL_OPTIONS` using `sbt.repository.config`. They do this after installing sbt and computing the sbt cache keys, because every JVM started afterwards prints `Picked up JAVA_TOOL_OPTIONS: …` to stderr ahead of its `java -version` output, which `sbt/setup-sbt` parses for its cache key. They leave `sbt.override.build.repos` unset, so sbt uses the listed defaults and retains repositories declared by each build, including plugin builds and child sbt processes. No Sonatype or Apache snapshot repositories are added globally; projects that need snapshots continue to declare them themselves. Builds that explicitly replace `externalResolvers` or enable repository overrides can still choose their own repository policy.

The sbt repositories file also retains the four default launcher repositories (`sbt-maven-releases`, `sbt-maven-snapshots`, `typesafe-ivy-releases` and `sbt-ivy-snapshots`), all marked `bootOnly`. They are available to the launcher, but excluded from the default build dependency repositories. The workflows' existing `/etc/hosts` blocks for `repo.scala-sbt.org` and `repo.typesafe.com` still apply.

sbt writes the extra repositories into generated POMs unless the build's `pomIncludeRepository` filter excludes them: sbt 1 writes Google, and sbt 2 also writes the explicitly named `maven-central` entry. Publish only passes the repositories file to the prefetch process. The publishing command starts with the original resolvers. If a command workflow's `cmd` publishes to a remote repository, set its `sbt-google-mirror` input to `false`. Local publications (`publishLocal`, `publishM2`) contain the extra entries as well, but Coursier ignores `<repositories>` in POMs when resolving.

For Gradle, the command workflow installs an init script into `init.d` of the Gradle user home. Wherever a build declares Maven Central or the Gradle Plugin Portal, which redirects to Central for files it doesn't host, the script adds Google's mirror right ahead of the first of them, keeping both as fallbacks, and marks all three as releases-only. With Gradle 9.3 and later, resolution also goes on to Central when the mirror fails, for example on HTTP 429; older versions fail the build. Right before tests run, the script also copies itself into the Gradle user home that Gradle TestKit uses by default, so builds that tests run with TestKit, like those of Gradle plugins, prefer the mirror too. Generated POMs and publications are unaffected.

As with Coursier, the fallback covers module metadata only, not individual JARs. Repositories are recognized by the plain URL they are declared with; lazy URLs are left alone. Content filters (`content { … }`) on Central or the Portal don't carry over to the mirror, so builds relying on them should set `gradle-google-mirror` to `false`.

For Maven, the command workflow writes `~/.m2/settings.xml` with an always-active profile that adds Google's mirror as releases-only repository and plugin repository. Maven asks it before Maven Central, and goes on to Central for each file the mirror doesn't serve, also on errors like HTTP 429. Unlike a `<mirror>`, this keeps Central. Profile repositories also come before those declared in POMs, and a `<mirror>` of `central` in global settings doesn't cover this one, so builds relying on either should set `maven-google-mirror` to `false`. A `settings.xml` the workflow didn't write is left alone.

Existing dependency caching remains enabled. The publishing workflow does not configure Gradle or Maven repositories, and standalone workflows have their own repository configuration. Callers that do not publish remotely from the command workflow need no new inputs; these defaults apply once the shared-workflow reference they use includes this change.

### Universal CMD task

This workflow is used for running any CMD task on matrix of Java versions and other dimensions.

Every matrix dimension will be access by environment variable like `MATRIX_$(uppercase(dimension_name))` (for example `MATRIX_JAVA`).


**Path**: [`.github/workflows/cmd.yml`](.github/workflows/cmd.yml)

**Image**: [`ubuntu-latest`](https://github.com/actions/runner-images#available-images)

**Uses actions**:
* [Coursier/Setup Action](https://github.com/coursier/setup-action)
* [Coursier/Cache Action](https://github.com/coursier/cache-action)
* [Upload Artifact](https://github.com/actions/upload-artifact) and [Download Artifact](https://github.com/actions/download-artifact) when requested

**Parameters**:

| Parameter                    | Since | Required           | Default | Description                                     | 
|------------------------------|-------|--------------------|---------|-------------------------------------------------|
| ref                          | 2.0.0 | :heavy_minus_sign: | ''      | Branch, tag or SHA for checkout                 |
| cmd                          | 2.0.0 | :exclamation:      | -       | Running command                                 |
| java                         | 2.0.0 | :heavy_minus_sign: | 17      | _AdoptJDK_ version (space/comma delimited list) |
| java-index                   | 3.3.1 | :heavy_minus_sign: | ''      | URL to JVM index source file                    |
| scala                        | 2.0.0 | :heavy_minus_sign: | ''      | _Scala_ version (space/comma delimited list)    |
| add-dimensions               | 2.0.0 | :heavy_minus_sign: | ''      | Other matrix dimensions (json object)           |
| include                      | 2.0.0 | :heavy_minus_sign: | []      | Matrix include's (json object array)            |
| exclude                      | 2.0.0 | :heavy_minus_sign: | []      | Matrix exclude's (json object array)            |
| fail-fast                    | 4.2.0 | :heavy_minus_sign: | true    | Cancel other matrix jobs when one fails         |
| cache-key                    | 2.0.0 | :heavy_minus_sign: | ''      | Key of custom cache                             |
| cache-path                   | 2.0.0 | :heavy_minus_sign: | ''      | Path of custom cache                            |
| upload-artifact              | 4.8.0 | :heavy_minus_sign: | ''      | Artifact name to upload after a successful command. `{0}` expands to the Java version. |
| download-artifact            | 4.8.0 | :heavy_minus_sign: | ''      | Artifact name to download from this run before the command. `{0}` expands to the Java version. |
| artifact-paths               | 4.8.0 | :heavy_minus_sign: | ''      | Files or directories relative to `$HOME`, one literal path per line. Required for either artifact input. |
| sbt-cache-enabled            | 4.8.1 | :heavy_minus_sign: | true | Restore and save the sbt build cache, including the default disk cache managed by `sbt/setup-sbt` |
| sbt-cache-namespace          | 4.3.0 | :heavy_minus_sign: | '' | Job-specific namespace for sbt 2 cache snapshots; empty uses `sbt/setup-sbt` defaults |
| sbt-google-mirror            | 4.4.0 | :heavy_minus_sign: | true    | Put Google's Maven Central mirror ahead of Central for sbt; set to `false` when `cmd` publishes to a remote repository |
| env                          | 2.0.0 | :heavy_minus_sign: | ''      | Custom ENV vars                                 |
| run-scheduled-in-forks       | 3.1.1 | :heavy_minus_sign: | false   | Run by schedule in fork                         |
| gradle-build-root            | 3.3.0 | :heavy_minus_sign: | ''      | Directory for Gradle builds                     |
| gradle-google-mirror         | 4.5.0 | :heavy_minus_sign: | true    | Google's Maven Central mirror for Gradle builds  |
| maven-google-mirror          | 4.6.0 | :heavy_minus_sign: | true    | Google's Maven Central mirror for Maven builds   |
| ignore-job-coursier-cache    | 3.4.0 | :heavy_minus_sign: | true    | `ignoreJob` parameter for Coursier Cache        |
| ignore-matrix-coursier-cache | 3.4.0 | :heavy_minus_sign: | true    | `ignoreMatrix` parameter for Coursier Cache     |
| extra-coursier-cache-key     | 3.4.0 | :heavy_minus_sign: | ''      | `extraKey` parameter for Coursier Cache         |


**How to use**:

```yaml
uses: playframework/.github/.github/workflows/cmd.yml@v3
with:
  java: 17, 21
  java-index: https://url/of/your/index.json
  scala: 2.12.19, 2.13.13, 3.3.1
  add-dimensions: >-
    {
      "color": [ "red", "green"]
    }
  cmd: sbt "-Dcustom_var=$CUSTOM_VAR" "-Dcolor=$MATRIX_COLOR" "-Djava=$MATRIX_JAVA" ++$MATRIX_SCALA test
  env: |
    CUSTOM_VAR=value
```

Use artifacts for outputs that another job in the same run requires. For example, a job that runs `sbt publishLocal publishM2` can set these inputs under `with`:

```yaml
upload-artifact: play-published-local-jdk{0}
artifact-paths: |
  .ivy2/local/org.playframework
  .m2/repository/org/playframework
```

In the consuming job, declare `needs` on the producer, use `download-artifact: play-published-local-jdk{0}` and specify the same paths. Each producer must have a unique artifact name in the run. Multiple consumers can download it. The workflow packs the paths with tar, including hidden files and file modes. List only outputs suitable for sharing with anyone who can read the repository.

The workflow requests 31 days of retention, one day beyond the 30-day rerun window, subject to repository limits. Rerunning the producer replaces its artifact. Missing paths, failed uploads and missing downloads fail the job.

For the custom `cache-key`/`cache-path` cache, `cmd` receives `CACHE_HIT_CUSTOM=true` only on an exact key match. Commands can check this value before regenerating restored files; a miss, partial match or skipped cache step must still run the producer.

Set `sbt-cache-namespace` to a distinct name for each job, such as `unit-tests`, to persist sbt 2's action cache (AC) and content-addressable storage (CAS) in `~/.cache/sbt`. An empty namespace keeps the disk cache managed by `sbt/setup-sbt`.

Snapshots are partitioned by runner OS/architecture, namespace, installed JDK and complete matrix. Keys also include a hash of the sbt build definition and the workflow run ID/attempt, so each successful job saves a fresh snapshot. Restores try the same build definition first, then fall back within the same partition; sbt decides which cached task results can be reused.

With a namespace, the workflow excludes the JDK's generated `rt.jar`. After the command and any artifact upload, it checks sbt 2's output records and removes unreferenced files from the local content store. This avoids saving both an archive and copies of its unpacked files. If the records or files do not match the expected format, the workflow skips pruning.

The first successful cold build records the uncompressed size of `~/.cache/sbt/v2`. If a later store exceeds twice that size after pruning, the workflow saves a reset marker in place of the store. The next build starts cold and sets a new baseline. A restore also discards any oversized store or one missing a valid baseline.

Set `sbt-cache-enabled: false` to skip both restoring and saving sbt build results, with or without a namespace. This leaves dependency caches, the sbt runner cache and local reuse during the job unchanged. Scheduled builds set `SBT_CACHE_TEST_RESULT=false` so sbt 2 executes tests again. Other events use `true`.

### Clean up Actions caches

[`.github/workflows/delete-caches.yml`](.github/workflows/delete-caches.yml) uses the GitHub API to clean up caches in the calling repository. It never checks out code. A scheduled or manual run on the default branch covers all branches and pull requests.

| Parameter | Since | Required | Default | Description |
|-----------|-------|----------|---------|-------------|
| `dry-run` | 4.11.0 | No | `true` | List the caches to keep and delete without changing them |

For a first trial, set `dry-run: true` on all events. The job log lists each cache and the reason for the decision. The summary shows the total size, the share held by open PRs and the planned cleanup.

Once you have reviewed the plan, use this example to enable cleanup on pushes and hourly runs. Adjust the branch filter to fit your repository. Add the same file to stable branches to clean up merged PRs there on push. The shared job queues overlapping runs, so leave concurrency settings out of the caller.

```yaml
name: Delete Caches

on:
  push:
    branches: [main, '[0-9]+.x', '[0-9]+.[0-9]+.x']
  schedule:
    - cron: "23 * * * *"
  workflow_dispatch:
    inputs:
      dry-run:
        description: Preview the cleanup without deleting caches
        type: boolean
        default: true

permissions:
  actions: write
  pull-requests: read

jobs:
  delete-caches:
    uses: playframework/.github/.github/workflows/delete-caches.yml@v4
    with:
      dry-run: ${{ github.event_name == 'workflow_dispatch' && inputs.dry-run }}
```

* A branch push can only remove caches of the PR merged into that branch by the pushed commit. Tag pushes and branch deletions are skipped.
* Scheduled and manual runs also catch late uploads and PRs closed without merging. Closed and merged PRs are eligible as soon as their builds finish, regardless of the result. A rerun may have to download dependencies again.
* On branches and open PRs, the cleaner groups Coursier, sbt/Ivy, setup-sbt disk and namespaced sbt build caches by ref, cache version and restore prefix. It keeps both the newest entry and the most recently used entry, including ties. Other entries are eligible after two hours without use. A rerun or revert may then need to rebuild or download some files.
* The cleaner skips affected refs while Check, Publish or Dependency Graph runs are queued or active. It checks again before deleting each batch. It leaves tag caches and unknown key formats on branches and open PRs alone.
* If GitHub still returns an incomplete cache or workflow run list after three attempts, cleanup stops with a warning. The summary shows how many caches were already deleted. The next sweep checks again.

Run the tests locally with `python3 -m unittest discover -s tests`. They simulate GitHub API responses.

### Submit dependency graphs

**Path**: [`.github/workflows/dependency-graph.yml`](.github/workflows/dependency-graph.yml)

This workflow submits dependency graphs for sbt builds in the caller repository using `ubuntu-latest` and Temurin 17 by default. `sbt/setup-sbt@v1` supplies its default runner; each build's `project/build.properties` selects the actual sbt version. It restores existing dependency and sbt caches without saving new ones, shares cached files between Central and Google, and applies the same sbt repositories configuration as the command workflow.

Keep the trigger, `contents: write` permission and concurrency group in the caller. For example, a repository with root and documentation builds can use:

```yaml
jobs:
  dependency-graph:
    uses: playframework/.github/.github/workflows/dependency-graph.yml@v4
    with:
      working-directories: '[".", "./docs/"]'
```

| Parameter | Since | Required | Default | Description |
|-----------|-------|----------|---------|-------------|
| `working-directories` | 4.7.0 | :heavy_minus_sign: | `["."]` | JSON array of build directories, in their existing submission order |
| `publish-local` | 4.10.0 | :heavy_minus_sign: | `false` | Run `sbt --server --batch +publishLocal` in the repository root before each non-root submission |
| `modules-ignore` | 4.7.0 | :heavy_minus_sign: | `''` | Space-separated modules to exclude, passed to every submission |
| `configs-ignore` | 4.7.0 | :heavy_minus_sign: | `''` | Space-separated configurations to exclude, passed to every submission |
| `java` | 4.7.0 | :heavy_minus_sign: | `17` | Temurin JDK version |
| `java-index` | 4.7.0 | :heavy_minus_sign: | `''` | Optional Coursier JVM index |
| `sbt-opts` | 4.7.0 | :heavy_minus_sign: | `''` | Options supplied through `SBT_OPTS` |
| `sbt-google-mirror` | 4.7.0 | :heavy_minus_sign: | `true` | Configure Google before Central for sbt |

Set `publish-local: true` if a sample needs the library built from the same commit. Each sample job publishes the library for all configured Scala versions on its own runner. This lets the sample resolve the library without waiting for the Publish workflow. The root job skips this step.

There is one isolated matrix job per directory, and the jobs can run concurrently. A failure does not cancel the other directories. Coursier cache restores use the command workflow's default cache keys, with fallback to other build caches; missing dependencies are downloaded normally. A caller that explicitly limits cache access must allow restores. Keep the directory order stable: it determines the correlators that distinguish the submissions and update their existing snapshots.

### Publishing to Sonatype

Publish runs `+update` and requests the available binary compiler bridges in a separate foreground JVM. It tries Google's Maven Central mirror first and keeps build-defined resolvers, including snapshot repositories. Even an exact cache hit can lack dependencies if the first build job to save that key resolved only part of the build. With sbt 1, compiling Scala 2.12 may still require downloading the bridge sources.

The prefetch step has no publishing credentials. It shares downloaded files with Maven Central's local cache before the original `cmd` starts, so the extra resolvers stay out of published POMs. A failed prefetch or a 10-minute prefetch timeout produces a warning and leaves the publishing command to resolve any missing dependencies. Set `sbt-prefetch: false` for custom builds that should skip this step.

If prefetch fails, files with missing, malformed or mismatched `.sha1` checksums stay in the Google cache. The publishing command can download them from Central. To match a custom build, set `sbt-prefetch-args` to the complete prefetch arguments on one line, for example `-DUSE_BSL=true ++3.x update scalaCompilerBridgeBinaryJar`. Arguments are split on whitespace without shell evaluation. An empty or whitespace-only value uses the default tasks. The publishing command stays unchanged.

For a custom `cmd` using sbt 2, use `sbt --server` to run in the foreground and avoid the thin client's five-minute startup timeout.

The entire job has a 60-minute limit on branches and a 120-minute limit on tags.

Snapshot and release jobs have read-only access to the Coursier and sbt/Ivy caches. They download missing dependencies locally, leaving the build jobs free to save the complete set even when publishing finishes first.

This workflow is used for publishing snapshots artifacts to [Sonatype Snapshots](https://oss.sonatype.org/content/repositories/snapshots/com/typesafe/play/) repository or release artifacts to [Maven Central](https://repo1.maven.org/maven2/com/typesafe/play/).

:warning: For using this workflow project must uses the [CI Release](https://github.com/sbt/sbt-ci-release) plugin.

**Path**: [`.github/workflows/publish.yml`](.github/workflows/publish.yml)

**Image**: [`ubuntu-latest`](https://github.com/actions/runner-images#available-images)

**Uses actions**:
* [Coursier/Setup Action](https://github.com/coursier/setup-action)
* [Coursier/Cache Action](https://github.com/coursier/cache-action)

**Parameters**:

| Parameter                 | Since | Required           | Default        | Description                              |
|---------------------------|-------|--------------------|----------------|------------------------------------------|
| ref                       | 2.0.0 | :heavy_minus_sign: | ''             | Branch, tag or SHA for checkout          |
| java                      | 1.0.0 | :heavy_minus_sign: | 17             | _AdoptJDK_ version                       |
| java-index                | 3.3.1 | :heavy_minus_sign: | ''             | URL to JVM index source file             |
| cmd                       | 3.3.0 | :heavy_minus_sign: | `sbt --server ci-release` | Running command                          |
| sbt-prefetch              | 4.9.0 | :heavy_minus_sign: | true           | Prefetch sbt dependencies and compiler bridges through Google |
| sbt-prefetch-args         | 4.9.0 | :heavy_minus_sign: | ''             | Override the default sbt prefetch arguments |
| gradle-build-root         | 3.3.0 | :heavy_minus_sign: | ''             | Directory for Gradle builds              |
| ignore-job-coursier-cache | 3.4.0 | :heavy_minus_sign: | true           | `ignoreJob` parameter for Coursier Cache |
| extra-coursier-cache-key  | 3.4.0 | :heavy_minus_sign: | ''             | `extraKey` parameter for Coursier Cache  |

**How to use**:

```yaml
uses: playframework/.github/.github/workflows/publish.yml@v3
```

### Validate Binary Compatibility

This workflow is used for validate binary compatibility the current version.

:warning: For using this workflow project must uses the [SBT MiMa](https://github.com/lightbend/mima) plugin.

**Path**: [`.github/workflows/binary-check.yml`](.github/workflows/binary-check.yml)

**Image**: [`ubuntu-latest`](https://github.com/actions/runner-images#available-images)

**Uses actions**:
* [Coursier/Setup Action](https://github.com/coursier/setup-action)
* [Coursier/Cache Action](https://github.com/coursier/cache-action)

**Parameters**:

| Parameter                 | Since | Required           | Default | Description                              | 
|---------------------------|-------|--------------------|---------|------------------------------------------|
| ref                       | 2.0.0 | :heavy_minus_sign: | ''      | Branch, tag or SHA for checkout          |
| java                      | 1.0.0 | :heavy_minus_sign: | 17      | _AdoptJDK_ version                       |
| java-index                | 3.3.1 | :heavy_minus_sign: | ''      | URL to JVM index source file             |
| sbt-cache-enabled         | 4.8.1 | :heavy_minus_sign: | true | Restore and save the sbt build cache, including the default disk cache managed by `sbt/setup-sbt` |
| sbt-cache-namespace       | 4.3.0 | :heavy_minus_sign: | '' | Job-specific namespace for sbt 2 cache snapshots; empty uses `sbt/setup-sbt` defaults |
| run-scheduled-in-forks    | 3.1.1 | :heavy_minus_sign: | false   | Run by schedule in fork                  |
| ignore-job-coursier-cache | 3.4.0 | :heavy_minus_sign: | true    | `ignoreJob` parameter for Coursier Cache |
| extra-coursier-cache-key  | 3.4.0 | :heavy_minus_sign: | ''      | `extraKey` parameter for Coursier Cache  |

**How to use**:

```yaml
uses: playframework/.github/.github/workflows/binary-check.yml@v3
```

The optional `sbt-cache-enabled` and `sbt-cache-namespace` inputs use the snapshot policy described for the [Universal CMD task](#universal-cmd-task), with the selected Java version as its matrix dimension. Use a distinct namespace such as `binary-check`.

### Validate Gradle Wrapper

This workflow is used to validate the checksums of [Gradle Wrapper](https://docs.gradle.org/current/userguide/gradle_wrapper.html) JAR files present in the source tree and fails if unknown Gradle Wrapper JAR files are found.

**Path**: [`.github/workflows/gradle-wrapper-validation.yml`](.github/workflows/gradle-wrapper-validation.yml)

**Image**: [`ubuntu-latest`](https://github.com/actions/runner-images#available-images)

**Uses actions**:
* [Gradle/Wrapper Validation Action](https://github.com/gradle/wrapper-validation-action)

**Parameters**:

| Parameter              | Since | Required           | Default | Description                     | 
|------------------------|-------|--------------------|---------|---------------------------------|
| ref                    | 3.3.0 | :heavy_minus_sign: | ''      | Branch, tag or SHA for checkout |

**How to use**:

```yaml
uses: playframework/.github/.github/workflows/gradle-wrapper-validation.yml@v3
```

### Mark Pull Request as Ready To Merge

This workflow is used for mark pull request as ready to merge and **should be last** in the workflows chain.

:warning: For using this workflow don't forget to configure the `needs` ([GA docs](https://docs.github.com/en/actions/using-workflows/advanced-workflow-features#creating-dependent-jobs)) attribute to make this workflow run last.

**Path**: [`.github/workflows/rtm.yml`](.github/workflows/rtm.yml)

**Image**: [`ubuntu-latest`](https://github.com/actions/runner-images#available-images)


**No Parameters**

**How to use**:

```yaml
needs: # Should be latest
  - "check-code-style"
  - "..."
  - "tests"
uses: playframework/.github/.github/workflows/rtm.yml@v3
```

### Generate documentation with Antora

This workflow is used for generate and optionally publish documentation with [Antora](http://antora.org).

**Path**: [`.github/workflows/antora.yml`](.github/workflows/antora.yml)

**Image**: [`ubuntu-latest`](https://github.com/actions/runner-images#available-images)

**Uses actions**:
* [Setup Node](https://github.com/actions/setup-node)
* [Cache](https://github.com/actions/cache)
* [GitHub Pages](https://github.com/peaceiris/actions-gh-pages)

**Parameters**:

| Parameter              | Since | Required           | Default                     | Description             | 
|------------------------|-------|--------------------|-----------------------------|-------------------------|
| path                   | 3.1.0 | :heavy_minus_sign: | `./`                        | Path with docs          |
| playbook               | 3.1.0 | :heavy_minus_sign: | `local-antora-playbook.yml` | Playbook file name      |
| publish                | 3.1.0 | :heavy_minus_sign: | false                       | Publish to GH Pages     |
| run-scheduled-in-forks | 3.1.1 | :heavy_minus_sign: | false                       | Run by schedule in fork |

**How to use**:

```yaml
uses: playframework/.github/.github/workflows/antora.yml@v3
```

## GitHub Actions Starter workflows

TODO

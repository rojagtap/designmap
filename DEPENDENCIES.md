# Dependencies

The project-authored code is MIT licensed. Vendored upstream files retain their
own licenses and notices; the root LICENSE does not relicense them.

| Component | Version | License offered | Option used | Upstream |
|---|---|---|---|---|
| TypeScript compiler | 5.9.3 | Apache-2.0 | Apache-2.0 | https://github.com/microsoft/TypeScript |
| ELK / elkjs | 0.12.1 | EPL-2.0 OR GPL-3.0-or-later | EPL-2.0 | https://github.com/kieler/elkjs |
| JavaParser Core | 3.27.0 | Apache-2.0 OR LGPL-3.0 | Apache-2.0 | https://github.com/javaparser/javaparser |

Each vendor directory includes LICENSE and SOURCE documentation with the exact
vendored-file SHA256 and versioned upstream URL. All three code payloads are
unchanged. JavaParser's Apache license text is supplied alongside its JAR because
the upstream JAR contains neither a license text nor a NOTICE file. Its original
manifest contains upstream author and JDK/build-tool metadata, not local paths.

JavaParser ships as an unchanged upstream binary JAR, the only binary in this
repository. Its SHA256 is
`11b0deeaeb29f2496e1704c8c6f7593f14901f7253a671b81bdaa531bead779f`.
To verify it, compare `shasum -a 256` on the bundled JAR with the checksum of
Maven Central artifact `com.github.javaparser:javaparser-core:3.27.0`.

The render assets (CSS and JavaScript in `designmap/render/assets/`) are project
code under the root MIT license, not a third-party dependency.

Apache-2.0 allows these unchanged components to be distributed beside MIT code
while retaining their license and notices. ELK remains a separate EPL-2.0
component, called by the layout adapter; no ELK source is relicensed to MIT.
EPL-2.0 permits this combination when its terms remain in force for ELK.
Its source is available at the versioned upstream link in its SOURCE.md, including
the bundled JavaScript shipped here. Preserve that source-availability notice and
the EPL license when redistributing. Any future ELK modifications must comply
with EPL-2.0's source-distribution obligations. The GPL/LGPL alternatives are
not the options relied on by this project.

External tools (not bundled): Python 3.11+ (PSF license), Node.js (MIT with its
third-party notices) for TypeScript/JavaScript and persisted layout, and a JDK
for Java extraction (license depends on the chosen distribution). Git is optional
for snapshot provenance; it is invoked read-only. Core Python extraction requires
no third-party Python packages. Browser pages load local ELK without a worker or
server. The optional skill needs a user-provided agent host and model access,
subject to that host's terms; the CLI itself never calls a model.

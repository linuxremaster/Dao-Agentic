# Temporal Notepad Tracer - complete offline installation

MPL-2.0 | v0.6.13 packaging revision 5

Download and extract the [installation ZIP](Dao-Temporal-Notepad-Tracer-v0.6.13-r5-installation.zip). It contains the runtime source, offline installer source, initialized clean SQLite seed, kernel, integrations, research, license and START_HERE.md. Python 3.11+ with sqlite3; no pip dependencies for offline installation.

From the extracted directory:

    python -B install.py install --destination /path/to/new/tracer
    python -B /path/to/new/tracer/install.py inspect --installation /path/to/new/tracer

For private recovery use the private snapshot's installer with --resume-snapshot. Never substitute the seed for missing live history. Back up the installed runtime, SQLite and evidence to restricted durable storage. See the [LLM recovery instructions](../TEMPORAL_NOTEPAD_TRACER_v0.6.13/integrations/recovery_checkpoint/AGENTS.md) and [human commands](../TEMPORAL_NOTEPAD_TRACER_v0.6.13/integrations/recovery_checkpoint/README.md).

r_t = P(X_t, B_t) = W_t

Archive SHA-256: cade1881b1d3409607079cfc11dcd4f2258181fc16f81a7a2be073a4044b7382
Archive bytes: 101136
Git blob: a3e0bd6f7ed2135bb0436f4cf9821d2026cc608b

Live private SQLite, captures and private handoffs are excluded. No kernel or executable change.

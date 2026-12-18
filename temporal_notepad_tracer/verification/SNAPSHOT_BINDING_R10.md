# r10 snapshot database binding repair

The capture wrapper allowed a database override, while snapshot invoked the installer against the installation's default database. A successful backup could therefore contain the wrong run. Capture revision 3 refuses before backup or readback if the resolved database paths differ. Matching paths use the existing snapshot, exclusive readback and restore route. Alternate database selection for backups is not added.

Verification, 2026-12-18: the packaged command was invoked against a non-default operational ledger while the installation held its seed. It returned the mismatch error without creating an archive or readback. The same command then backed up a private copy of the actual ledger in the matching installation, the local readback matched, and restoration reproduced each stored event and the pending resume result. No live ledger was migrated. Private ledger and restored artifacts are withheld; this is not independent off-machine durability or judgment evidence.

The 40-file payload retains the r9 fileset. The [immediate package patch](R9_TO_R10_SOURCE.patch) was applied forward and backward against extracted release bytes. The [distribution manifest](../dist/DISTRIBUTION.json) binds both ZIP endpoints. The r9 ZIP, seed, core, kernel, gate and prior layout evidence are retained unchanged.

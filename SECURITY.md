# Security

## Report a vulnerability

Please do not open a public issue. Use **Report a vulnerability** on the
[Security tab](https://github.com/rene-timmermans/SyncShallot/security/advisories/new).
Reports in Dutch or English are welcome. Describe the version, the operating system and the steps.
Leave out names of your own files and folders, or replace them with made-up ones.

Only the [latest release](https://github.com/rene-timmermans/SyncShallot/releases/latest) receives fixes.
The Windows program contains its own copy of Python and Qt, so their fixes arrive through a new
SyncShallot release.

## Check a download

Releases after 1.3.4 carry a signed statement of the workflow and commit that built them:

```sh
gh attestation verify FILE --repo rene-timmermans/SyncShallot
```

`SHA256SUMS` in each release detects damaged downloads: `sha256sum --ignore-missing -c SHA256SUMS`.

## Good to know

- File and folder names on scanned drives, and profiles from someone else, are untrusted input.
- SyncShallot is a single-user tool. It protects against mistakes, but it is not a security boundary
  against a hostile program that already runs under your own account.
- Recovery copies are not encrypted. Files from an encrypted backup drive are copied to the drive
  that holds the recovery folder.

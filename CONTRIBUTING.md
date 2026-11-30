# Contributing to Save Garage

Thanks for wanting to help. Save Garage is a free, open-source save editor for GTA VI story mode, and it gets better
because players report what works, what doesn't, and send fixes.

## Reporting a problem or asking for a feature

- Use the [issue forms](https://github.com/NotHGM/save-garage/issues/new/choose). They ask for the version, how you
  run Save Garage, where the save is from and which step went wrong, which is usually enough to find the cause.
- Check the [troubleshooting guide](https://savegarage.dev/guide#troubleshooting) first: it covers every error message
  the app shows.
- **Never attach a save file or a backup.** A GTA VI save holds your PlayStation account ID. If a save is needed, it
  will be asked for privately. Hide account names in screenshots.
- A security problem goes through [SECURITY.md](SECURITY.md), not a public issue.

## Pull requests

- **One topic per pull request.** Larger changes are easier to agree on in an issue first.
- **Story mode only.** Nothing for GTA Online, trophies or PSN data.
- **Edits that match what the game writes.** Save Garage changes a save the way the game itself would. A change that
  writes rows or values no game-written save has needs evidence from real saves, and is offered as experimental until
  it has been loaded on a console.
- **No save files, backups, account names or IDs** in the code, tests, screenshots or the description.
- **Tests:** run the unit tests (`cd tests && python3 -m unittest discover -s .`) and say what you tested, on which
  saves, and whether it was loaded on a console. Saying plainly what wasn't tested is fine.
- **Text in the page:** English is enough. The 12 translations can be left to the maintainer.
- **Code from other projects:** say where it comes from and under which licence, so its notice can be kept.

## Running it from source

- Windows: `scripts\run_from_source.bat`
- macOS and Linux: `scripts/run_from_source.sh`

See the README for what each needs.

## Credit

Everyone whose pull request, report or research goes into a release is named in the release notes, and contributors are
listed in [CREDITS.md](CREDITS.md) and the app's Credits view.

## Licence

Save Garage is released under the GNU GPL v3 with the additional terms in [NOTICE](NOTICE). By sending a pull request,
you agree that your contribution is released under the same terms.

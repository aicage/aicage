# Configuration inheritance contract

Agent configuration is resolved from global configuration, ancestor directory-tree configuration from outermost to
innermost, and project configuration.

## Base selection

Base selection uses normal scope precedence: an unset lower-scope base inherits the nearest explicit base from a higher
scope. Textual displays that effective inherited base and does not save it as a local value merely by opening or
accepting the configuration. Textual runs ignore the CLI `--base` option; use the menu to change the base.
The option remains available for no-menu runs and configuration updates.

## Tri-state mount options

Git config, Git root, SSH, and GnuPG are tri-state options in global and tree configuration:

- `Auto` is stored as unset.
- `On` is stored as `true`.
- `Off` is stored as `false`.

Unset means use the option's normal default. For these options, that default is enabled when the required host resource
is available.

They are tri-state because their default is `true`: storing only `true` and `false` preserves the distinction
between an explicit user decision and the default.

The first explicit inherited value wins. For example, global `ssh: true` wins over a tree `ssh: false` and a project
`ssh: true`.

An inherited explicit `true` or `false` locks the corresponding Textual control. An inherited `Auto` value is unset and
does not lock it. Stored lower-scope values that conflict with an inherited winner are ignored and removed when that
lower-scope configuration is next saved.

Locking prevents hard-to-explain chains of conflicting values across global, tree, and project configuration.

## Default-false options

Docker and extension selection are default-false options for inheritance.

- Docker stores only `true`; `false` is unset and must not be stored.
- Extension selection is represented by membership in `extensions`; absence means not selected.
- An inherited enabled value locks the corresponding Textual control.

Existing stored `false` values for Docker are treated as unset when configuration is loaded.

Extension mounts follow extension selection and cannot be changed independently. Existing `extension_mounts`
settings do not affect which mounts are used and are omitted when configuration is saved.

Enabled inherited values are locked for the same reason as tri-state values: lower scopes must not create conflicting
configuration chains.

## Custom shares

Custom shares are additive. Their identity is the normalized host path; `:ro` is an access-mode attribute, not part of
that identity. The first inherited value for a host path wins, inherited shares are locked in Textual, and lower-scope
duplicates are omitted from the effective configuration.

## CLI mount options

For a no-menu agent run, `--git`, `--ssh`, and `--gpg` are applied after inherited and project configuration are merged.
They override the effective configuration for that run only and are not saved.

Interactive Textual runs ignore `--git`, `--ssh`, and `--gpg`. The menu shows the stored/inherited configuration and
applies the locking rules above.

These options are primarily useful as non-interactive, one-run overrides. Showing them in Textual would require making
their temporary override state visible. Saving such an override would violate the inheritance contract, while tracking
it through the menu solely to avoid saving it adds complexity without enough benefit. Interactive users can change the
global, tree, or project configuration directly.

## CLI extension selection

Textual runs ignore `--extension`. In a no-menu agent run, the supplied extension list replaces the effective extension
selection for that run only; inherited and stored project selections are not changed or saved.

A no-menu global or tree configuration update writes the supplied list into that scope's local configuration. Inherited
extension selections remain inherited, and the normal additive merge determines the effective selection.

## CLI custom shares

Textual runs ignore `--share`. In a no-menu agent run, the supplied list replaces the effective custom-share list for
that run only. Extension shares and aicage's required mounts remain separate and are unaffected.

A no-menu global or tree configuration update writes the supplied list into that scope's local configuration.

## CLI Docker option

`--docker` accepts `on` or `off`; omitting the value means `on`.

Textual runs ignore `--docker`. For a no-menu agent run, it overrides the effective Docker setting for that run only and
is not saved. Thus `--docker off` can temporarily disable an inherited enabled Docker mount.

For a no-menu global or tree configuration update, `--docker on` stores the local enabled value, while `--docker off`
unsets the local Docker value. Since Docker inherits only enabled values, unsetting it cannot disable an inherited
enabled Docker mount.

## CLI Docker run arguments

Stored Docker run arguments are additive: global, tree, and project values are applied in scope order.

Textual runs ignore raw CLI Docker run arguments. In a no-menu agent run, supplied arguments are appended after the
effective stored arguments for that run only and are not saved.

A no-menu global or tree configuration update replaces that scope's local Docker run arguments when they are supplied.
When omitted, it preserves that scope's existing local value. Inherited Docker run arguments remain additive.

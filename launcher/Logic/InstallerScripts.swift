/// What the installer package runs around the copy of the app. Both get the app's place as their second argument.
enum InstallerScripts {
    /// The archive of the game's DAISY folder, beside the scripts.
    static let archive = "saves.tgz"

    /// A former copy of the game leaves first: files it has and the new one lacks would break the app's signature.
    static let before = #"""
    #!/bin/bash
    app="$2"
    [ -e "$app" ] || exit 0
    [ -f "$app/Contents/Resources/daisy-root" ] || { echo "DAISY did not make $app: it is not replaced"; exit 1; }
    rm -rf "$app"
    """#

    /// The app is given to whoever installs it, as if they had copied it; their DAISY folder is made from the archive
    /// only when they have none, so that an installation never touches saves.
    static let after = #"""
    #!/bin/bash
    app="$2"; here="$(cd "$(dirname "$0")" && pwd)"
    user=$(/usr/bin/stat -f %Su /dev/console); case "$user" in root|_*|"") user="$USER";; esac
    if [ "$(id -u)" = 0 ]; then
        chown -R "$user:$(id -gn "$user")" "$app"
        as() { /usr/bin/sudo -u "$user" "$@"; }
    else
        as() { "$@"; }
    fi
    chmod -R u+w,a+rX "$app"
    [ -s "$here/saves.tgz" ] || exit 0
    root=$(head -1 "$app/Contents/Resources/daisy-root")
    home=$(/usr/bin/dscl . -read "/Users/$user" NFSHomeDirectory | /usr/bin/sed 's/^NFSHomeDirectory: *//')
    case "$root" in "~/"*) [ -d "$home" ] || exit 0; root="$home/${root#??}";; /*) ;; *) exit 0;; esac
    [ -e "$root" ] && { echo "$root is there already: it is left as it is"; exit 0; }
    new="$root.installing"; as rm -rf "$new"
    as mkdir -p "$new" && as /usr/bin/tar -xzf - -C "$new" < "$here/saves.tgz" && as mv "$new" "$root" || { as rm -rf "$new"; echo "the saves were not put back in $root"; }
    exit 0
    """#
}

import CoreFoundation

@main
enum Main {
    static func main() {
        enableHighResolution()
        LauncherApp.main()
    }

    /// The app's Info.plist asks for one pixel a point, which converted games count on. The launcher shares that file and
    /// needs sharp text: AppKit reads the key when the application object is made, from this dictionary.
    private static func enableHighResolution() {
        guard let info = CFBundleGetInfoDictionary(CFBundleGetMainBundle()) else { return }
        let key = Unmanaged.passUnretained("NSHighResolutionCapable" as CFString).toOpaque()
        let yes = Unmanaged.passUnretained(kCFBooleanTrue as CFBoolean).toOpaque()
        CFDictionarySetValue(unsafeDowncast(info as AnyObject, to: CFMutableDictionary.self), key, yes)
    }
}

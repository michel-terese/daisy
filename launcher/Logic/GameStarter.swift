import Darwin

/// Gives the process back to the game: same process, so same place in the Dock, same sandbox, same bundle.
enum GameStarter {
    static let skipVariable = "DAISY_LAUNCHER"

    /// Does not come back when the game starts; the error is why it did not.
    static func start(_ executable: String) -> Int32 {
        setenv(skipVariable, "0", 1)
        var attributes: posix_spawnattr_t?
        var actions: posix_spawn_file_actions_t?
        posix_spawnattr_init(&attributes)
        posix_spawn_file_actions_init(&actions)
        // the game gets the standard files only, not what the window opened
        posix_spawnattr_setflags(&attributes, Int16(POSIX_SPAWN_SETEXEC | POSIX_SPAWN_CLOEXEC_DEFAULT))
        for file in [STDIN_FILENO, STDOUT_FILENO, STDERR_FILENO] where fcntl(file, F_GETFD) != -1 {
            posix_spawn_file_actions_addinherit_np(&actions, file)
        }
        var arguments: [UnsafeMutablePointer<CChar>?] = [strdup(executable), nil]
        let error = posix_spawn(nil, executable, &actions, &attributes, &arguments, environ)
        unsetenv(skipVariable)
        return error
    }
}

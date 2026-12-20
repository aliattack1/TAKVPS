package dev.takvps.takvps;

/** One server the user added in the app (from the widget export). */
final class Server {
    String id;
    String name;
    String host;
    int port = 22;
    String username;
    String auth = "password";        // "password" | "key"
    String password;                 // plaintext — the app decrypted it from the vault on export
    String privateKey;               // OpenSSH PEM ("key" auth); may be null
    String keyPassphrase;            // may be null
    boolean hasSecret;               // a secret is SAVED (even if export couldn't decrypt it)
    String color = "#3B82F6";

    /** Human label: name, else host. */
    String label() {
        return name == null || name.isEmpty() ? host : name;
    }

    /** When the export carries no usable credential, prefix the error with
     *  WHY auth will fail — much clearer than a bare "Auth fail". */
    String credentialHint(android.content.Context ctx) {
        boolean empty = "key".equals(auth)
                ? (privateKey == null || privateKey.trim().isEmpty())
                : (password == null || password.isEmpty());
        if (!empty) {
            return "";
        }
        if (!hasSecret) {
            return ctx.getString(R.string.widget_err_no_secret_saved) + "\n";
        }
        return ctx.getString(R.string.widget_err_secret_not_exported) + "\n";
    }
}

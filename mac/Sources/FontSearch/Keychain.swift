import Foundation
import Security

/// The Anthropic API key, kept in the login Keychain. Same item name the engine and the old installer use.
enum Keychain {
    private static let service = "font-search-anthropic"
    private static var account: String { NSUserName() }

    static func readKey() -> String? {
        let query: [String: Any] = [
            kSecClass as String: kSecClassGenericPassword,
            kSecAttrService as String: service,
            kSecReturnData as String: true,
            kSecMatchLimit as String: kSecMatchLimitOne,
        ]
        var item: CFTypeRef?
        guard SecItemCopyMatching(query as CFDictionary, &item) == errSecSuccess,
              let data = item as? Data, let key = String(data: data, encoding: .utf8),
              !key.isEmpty else { return nil }
        return key
    }

    @discardableResult
    static func saveKey(_ key: String) -> Bool {
        let data = Data(key.utf8)
        let match: [String: Any] = [kSecClass as String: kSecClassGenericPassword, kSecAttrService as String: service]
        if SecItemCopyMatching(match as CFDictionary, nil) == errSecSuccess {
            return SecItemUpdate(match as CFDictionary, [kSecValueData as String: data] as CFDictionary) == errSecSuccess
        }
        var add = match
        add[kSecAttrAccount as String] = account
        add[kSecAttrLabel as String] = "Font Search: Anthropic API key"
        add[kSecValueData as String] = data
        return SecItemAdd(add as CFDictionary, nil) == errSecSuccess
    }
}

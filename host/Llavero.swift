// Llavero del Mac para la clave de Agentica (fase 6, decisión 0022 de Agentica).
// La clave se guarda como contraseña genérica de esta app: otra app que quiera leerla necesita tu permiso.
// El motor (Python) solo la tiene en memoria; nunca se escribe en archivos ni llega a la ventana.
import Foundation
import Security

enum Llavero {
    static let servicio = "Ranvi_Asistente_IA · Agentica"     // nombre interno: cambiarlo haría perder la conexión ya guardada

    /// Guarda (o reemplaza) la clave. La cuenta del ítem es la dirección de Agentica.
    @discardableResult
    static func guardar(origen: String, clave: String) -> Bool {
        borrar()
        let item: [String: Any] = [
            kSecClass as String: kSecClassGenericPassword,
            kSecAttrService as String: servicio,
            kSecAttrAccount as String: origen,
            kSecAttrLabel as String: "Ranvi · Agentica (\(origen))",
            kSecAttrAccessible as String: kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly,   // no viaja a otros equipos
            kSecValueData as String: Data(clave.utf8),
        ]
        return SecItemAdd(item as CFDictionary, nil) == errSecSuccess
    }

    /// La clave guardada y su dirección, o nil si no hay conexión.
    static func leer() -> (origen: String, clave: String)? {
        let q: [String: Any] = [
            kSecClass as String: kSecClassGenericPassword,
            kSecAttrService as String: servicio,
            kSecReturnAttributes as String: true,
            kSecReturnData as String: true,
            kSecMatchLimit as String: kSecMatchLimitOne,
        ]
        var r: CFTypeRef?
        guard SecItemCopyMatching(q as CFDictionary, &r) == errSecSuccess, let d = r as? [String: Any],
              let origen = d[kSecAttrAccount as String] as? String, let datos = d[kSecValueData as String] as? Data,
              let clave = String(data: datos, encoding: .utf8) else { return nil }
        return (origen, clave)
    }

    @discardableResult
    static func borrar() -> Bool {
        let q: [String: Any] = [kSecClass as String: kSecClassGenericPassword, kSecAttrService as String: servicio]
        let st = SecItemDelete(q as CFDictionary)
        return st == errSecSuccess || st == errSecItemNotFound
    }
}

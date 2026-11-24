# Por qué el guardián va dentro del bucle

Cuando un modelo redacta un texto para publicar, lo fácil es revisarlo al final. Pero si la revisión va dentro del
bucle, cada fallo vuelve al modelo con su motivo y el segundo intento ya sabe qué corregir. Las reglas son funciones
de Python que devuelven None si pasan o el motivo si fallan, y ninguna llama a un modelo. Cuento cómo bloquear un
enlace inventado y por qué una regla que bloquea vale más que diez que avisan.

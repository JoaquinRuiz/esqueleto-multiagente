# Siete agentes y una sola SQLite

Los agentes no se hablan entre sí: cada uno lee lo que le toca del estado y deja su rastro. Así un paso que se corta
a medias se retoma sin repetir trabajo, y todo lo que ha pasado se puede consultar con una línea de SQL. El contrato
de un agente es un nombre y una función que recibe un modelo y devuelve otro.

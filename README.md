# Lab 4 - Thompson AFN
# Antony Saz

#link de youtube:

Programa en Python para:

- leer expresiones regulares desde un archivo,
- construir el AFN usando el algoritmo de Thompson,
- generar una imagen SVG del grafo,
- simular una cadena `w` e imprimir `sí` o `no`.

## Uso

```powershell
python main.py expresiones.txt
```

Cada linea del archivo puede tener este formato:

```text
expresion ; cadena
```

Tambien puede poner solo la expresion y pasar una cadena comun:

```powershell
python main.py expresiones.txt --cadena abb
```


Las imagenes se guardan en la carpeta `salida/`.


## Operadores soportados

- `|` union
- concatenacion implicita: `ab`, `(a|b)abb`
- `*` o `∗` cerradura de Kleene
- `+` una o mas repeticiones
- `?` cero o una aparicion
- `ε`, `eps`, `epsilon` cadena vacia

Si la consola no permite escribir `ε`, use `eps` o `epsilon`.

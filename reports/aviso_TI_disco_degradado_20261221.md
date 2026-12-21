# Aviso: el pool ZFS `data` está degradado — un disco expulsado, sin redundancia

**Fecha:** 21 de diciembre de 2026
**Servidor:** el de las cuatro RTX 3090 (usuarios `nap` y `tomomd`)
**Detectado por:** `zpool status data`, al investigar una caída de rendimiento de lectura

## El estado

```
  pool: data
 state: DEGRADED
status: One or more devices are faulted in response to persistent errors.
action: Replace the faulted device, or use 'zpool clear' to mark the device repaired.
  scan: scrub repaired 0B in 13:42:36 with 0 errors on Sun Nov  8 14:06:37 2026

	NAME                        STATE     READ WRITE CKSUM
	data                        DEGRADED     0     0     0
	  raidz1-0                  DEGRADED     0     0     0
	    wwn-0x5000039b08d02b91  ONLINE       0     0     0
	    wwn-0x5000039b08d03477  ONLINE       0     0     0
	    wwn-0x5000039b08d009e6  ONLINE       0     0     0
	    wwn-0x5000039b08d0081f  FAULTED     85     0     0  too many errors

errors: No known data errors
```

## El disco

| | |
|---|---|
| Identificador ZFS | `wwn-0x5000039b08d0081f` |
| Alias SCSI | `scsi-35000039b08d0081f` |
| Dispositivo de bloque | **`/dev/sde`** (particiones `sde1` y `sde9`) |
| Motivo de la expulsión | 85 errores de lectura acumulados (`too many errors`) |

El enlace en `/dev/disk/by-id/` data del **9 de diciembre a las 10:34**, que es
cuando se enumeró por última vez; no se ha podido determinar la fecha exacta de
la expulsión porque `zpool events` y el registro del kernel requieren permisos
de administrador, y `smartctl` no está instalado en el sistema.

## Por qué es urgente

**El pool es un `raidz1` de cuatro discos, que tolera exactamente un fallo. Ese
fallo ya se ha producido, así que ahora mismo no queda ninguna redundancia: la
pérdida de un segundo disco destruiría el pool completo.**

| | |
|---|---:|
| Capacidad del pool | 50,9 T |
| Ocupado | 23,0 T (45 %) |
| Datos del usuario `nap` | 15,9 T |
| Datos del usuario `tomomd` | 597 G |

No hay errores de datos todavía (`No known data errors`), y el último scrub
completo —8 de noviembre— reparó 0 bytes sin errores. El problema no es
corrupción: es que se ha agotado el margen de fallo.

## Impacto ya visible

Cada lectura se reconstruye por paridad a partir de los tres discos
supervivientes. Medido el 21 de diciembre con lecturas secuenciales de 1 GB:

| Situación | Rendimiento |
|---|---:|
| 8 dic 2026, pool sano, **con tres trabajos compitiendo** | 328 MB/s |
| Especificación del pool sano, un solo flujo | ~503 MB/s |
| **21 dic 2026, pool degradado, sin apenas carga** | **139 y 183 MB/s** |

Esto ha multiplicado por unas tres veces la duración de los entrenamientos que
leen del pool.

## Lo que se pide

1. **Sustituir el disco `/dev/sde`** (`wwn-0x5000039b08d0081f`) y lanzar el
   `zpool replace` correspondiente, con prioridad, por la ausencia de
   redundancia.
2. Si se sospecha que el fallo es del cable o del backplane y no del disco,
   valorar `zpool clear` **antes** de sustituirlo, pero sin dejar el pool
   degradado más tiempo del necesario.
3. Instalar `smartutils` / `smartmontools` en el servidor, para poder
   diagnosticar el estado de los discos sin adivinar.
4. Valorar una alerta automática sobre `zpool status`: este fallo ha estado
   presente un tiempo indeterminado sin que nadie lo supiera.

**No se ha ejecutado ninguna acción sobre el pool**, al ser infraestructura
compartida y requerir permisos de administrador.

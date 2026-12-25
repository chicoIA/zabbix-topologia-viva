# SPDX-License-Identifier: AGPL-3.0-or-later
import logging

logging.getLogger("agente").addHandler(logging.NullHandler())  # o aviso esperado por um teste não suja a saída; assertLogs continua valendo

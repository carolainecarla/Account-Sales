// fnPrimeiroDoMes — normaliza uma data para o 1º dia do mês (chave de câmbio e metas).
(Data as nullable date) as nullable date =>
    if Data = null then null else Date.StartOfMonth(Data)

# DL110 / D110 — Label Studio

Aplicativo de etiquetas térmicas via Bluetooth Low Energy (BLE), para modelos AiYin D110 compatíveis.

**Estado:** v0.3.4 experimental. Testes computacionais não substituem homologação física. O aplicativo nunca busca ou imprime automaticamente: o usuário deve buscar, selecionar a impressora, autorizar o lote e confirmar o resultado de cada etiqueta. Não há retransmissão automática após falha.

## Uso no Windows

1. Instale Python 3.10+ com Tkinter.
2. Execute `py -m pip install -r requirements.txt`.
3. Execute `py GF_MAC_Label_Studio_v034.py`.
4. Clique **Buscar D110** e selecione sua impressora BLE.
5. Importe uma imagem PNG ou use o editor / exemplos gerados localmente.
6. Ajuste **X/Y** e observe a prévia atualizada automaticamente. Use setas para mexer exatamente um pixel. Clique **Salvar** para persistir ou **Restaurar** para recuperar o padrão.
7. Selecione etiquetas, informe cópias, **Adicionar à fila**, **Confirmar lote**. Verifique a etiqueta física a cada confirmação.

Ajuste padrão: **X +0,50 mm, Y +0,10 mm** (aproximadamente +4 e +1 pixel). Valores positivos movem imagem à direita/para baixo. Um pixel equivale a aproximadamente 0,1251 mm a 203 dpi. Alterações de centésimos de mm podem não mudar o raster por arredondamento.

**Parâmetros preservados:** mídia 40×15 mm; raster 320×96 px; 203 dpi; pausa de 2 ms entre blocos de raster BLE; até 20 bytes por bloco; lote máximo de 20 unidades. Não executar duas instâncias ao mesmo tempo.

A versão pública cria três etiquetas demonstrativas locais. **Não publica os 28 PNGs originais do catálogo privado**, cujos direitos e autorizações de redistribuição permanecem pendentes. Importe seus próprios PNGs. Os arquivos pessoais, as configurações e o histórico ficam em `%LOCALAPPDATA%/DL110-Impressora_Termica/LabelStudio` e não devem ser enviados ao GitHub.

**Compatibilidade:** o envio confirma protocolo de identificação D110 e firmware **V1.0.4** por segurança. Outras versões de firmware ainda exigem estudo e autorização específica. A impressão pode ser diferente da obtida no aplicativo oficial. Inicie com uma etiqueta e inspecione densidade, alimentação, alinhamento e margens. BLE pode não ser suportado em adaptadores antigos.

Este é um projeto independente e não oficial. A sequência de comandos BLE tem natureza experimental; não indica validação para todos os modelos D110. Não envie comandos enquanto a impressora estiver executando outras tarefas.

Consulte [README.md](README.md), [CREDITS.md](CREDITS.md) e [RELEASE_NOTES.md](RELEASE_NOTES.md).

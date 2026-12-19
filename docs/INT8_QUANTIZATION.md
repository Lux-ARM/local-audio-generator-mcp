# Quantification INT8 Weight-Only d'ACE-Step (documentation)

Cette page décrit la quantification INT8 *weight-only* du DiT ACE-Step 1.5 2B Turbo
telle que pratiquée par le pipeline Python de référence, et ce que nous avons observé.

## Principe

- Seuls les **poids** des couches linéaires du décodeur DiT sont quantifiés en INT8 (par ligne,
  échelle symétrique) ; les activations restent en BF16.
- La quantification est appliquée par **TorchAO** au chargement du modèle BF16.
- Le checkpoint quantifié se comporte comme un `state_dict` normal : chaque poids est un
  `AffineQuantizedTensor` (données INT8 + échelles), sérialisable par `torch.save`.

## Bibliothèques et versions validées (sur notre machine)

| Élément | Version |
|---|---|
| PyTorch | 2.7.1+cu126 |
| TorchAO | 0.16.0 |
| Transformers | 4.57.6 |
| Python | 3.12.16 (`env-music`) |

`Int8WeightOnlyConfig` (version 1) émet un avertissement de dépréciation dans TorchAO 0.16.0.

## Conditions matérielles observées

RTX 4050 Laptop 6 Go de VRAM, 16 Go de RAM, Windows 11. Le pipeline utilise l'offload CPU
du DiT ; la VRAM mesurée reste autour de 3,2 Go pendant la diffusion.

## Résultats observés sur notre machine

Mesures de notre prototype de checkpoint INT8 persistant comparé au chargement BF16 + quantification runtime :

| Mesure | Runtime BF16→INT8 | Checkpoint INT8 direct |
|---|---:|---:|
| Taille sur disque (DiT) | 4,46 Gio | 3,0 Gio |
| Chargement du service | 42,4 s | 37,5 s |
| Pic de mémoire privée au chargement | 13,8 Go | 11,3 Go |
| VRAM pendant la génération | 3 153 MiB | 3 153 MiB (identique) |
| Temps de génération moyen | 43,2 s | 47,3 s |
| Erreur relative de quantification (couche testée) | - | 1,1 % |

**Ces chiffres sont des observations locales, pas des garanties générales** : ils dépendent
du matériel, du pilote, des versions et du contenu généré. Sur d'autres machines, le gain de
chargement et la mémoire peuvent différer ; la VRAM ne diminue pas (les activations restent BF16).
La qualité audio n'est pas mesurée objectivement - elle exige une écoute humaine.

## Limites de performance

- Le transfert des poids quantifiés vers le GPU est plus lent que le transfert BF16
  (`NotImplementedError` sur le chemin rapide de PyTorch → transfert paramètre par paramètre).
- La diffusion peut être légèrement plus lente avec des poids INT8 qu'avec des poids BF16
  sur cette pile logicielle.
- La quantification n'apporte **aucun gain de VRAM** à l'inférence (poids seuls).

## Précautions avant de remplacer le modèle BF16

1. Conserver le checkpoint BF16 : le checkpoint INT8 est un artefact **dérivé, local, non distribué**.
2. Valider une génération de contrôle (instrumentale et vocale) avant tout remplacement.
3. Ne pas considérer l'INT8 comme « prêt pour la production » : format de sérialisation maison,
   `weights_only=False` au chargement, configuration TorchAO v1 dépréciée.
4. Vérifier que les autres composants (VAE, encodeur texte, configs, `silence_latent.pt`)
   restent disponibles à côté du checkpoint INT8.

# Comparison with existing benchmarks

RIDDLE and the benchmarks that the paper discusses in its related work.

| Target | Benchmark | Ambiguity | Resolution | Sources | Real |
|---|---|---|---|---:|---|
| QA over text | AmbigQA [1] | yes | all readings | 1 | yes |
| Text-to-SQL | AmbiQT [2] | yes | all readings | 1 | no |
| Text-to-SQL | AMBROSIA [3] | yes | all readings | 1 | no |
| Text-to-SQL | PRACTIQ [4] | yes | given reply | 1 | no |
| Text-to-SQL | BIRD-INTERACT [5] | yes | ask | 1 | no |
| KGQA | QALD-10 [6] | no | n/a | 1 | yes |
| KGQA | LC-QuAD 2.0 [7] | no | n/a | 2 | yes |
| KGQA | CLEAR-KGQA [8] | no | ask | 1 | yes |
| Federation | FedShop [9] | n/a | n/a | 20–200 | no |
| Federated KGQA | RIDDLE | yes | ask if needed | 88 | yes, except six sources |

- *Ambiguity*: readings are annotated.
- *Resolution*: what a system does with an ambiguous question.
- *Sources*: number of text collections, databases, knowledge graphs or endpoints that the benchmark provides.
- *Real*: the data is not generated. Six of the 45 sources of RIDDLE are sample or synthetic data.
- *n/a*: not applicable.

## References

1. Min, S., Michael, J., Hajishirzi, H., Zettlemoyer, L.: AmbigQA: Answering Ambiguous Open-domain Questions. In: Proceedings of the 2020 Conference on Empirical Methods in Natural Language Processing (EMNLP 2020), pp. 5783–5797. Association for Computational Linguistics (2020). https://doi.org/10.18653/v1/2020.emnlp-main.466
2. Bhaskar, A., Tomar, T., Sathe, A., Sarawagi, S.: Benchmarking and Improving Text-to-SQL Generation under Ambiguity. In: Proceedings of the 2023 Conference on Empirical Methods in Natural Language Processing (EMNLP 2023), pp. 7053–7074. Association for Computational Linguistics (2023). https://doi.org/10.18653/v1/2023.emnlp-main.436
3. Saparina, I., Lapata, M.: AMBROSIA: A Benchmark for Parsing Ambiguous Questions into Database Queries. In: Advances in Neural Information Processing Systems 37 (NeurIPS 2024), Datasets and Benchmarks Track, pp. 90600–90628 (2024). https://doi.org/10.52202/079017-2876
4. Dong, M., Ashok Kumar, N., Hu, Y., Chauhan, A., Hang, C.-W., Chang, S., Pan, L., Lan, W., Zhu, H., Jiang, J., Ng, P., Wang, Z.: PRACTIQ: A Practical Conversational Text-to-SQL Dataset with Ambiguous and Unanswerable Queries. In: Proceedings of the 2025 Conference of the Nations of the Americas Chapter of the Association for Computational Linguistics: Human Language Technologies (NAACL 2025), Volume 1: Long Papers, pp. 255–273. Association for Computational Linguistics (2025). https://doi.org/10.18653/v1/2025.naacl-long.13
5. Huo, N., Xu, X., Li, J., Jacobsson, P., Lin, S., Qin, B., Hui, B., Li, X., Qu, G., Si, S., Han, L., Alexander, E., Zhu, X., Qin, R., Yu, R., Jin, Y., Zhou, F., Zhong, W., Chen, Y., Liu, H., Ma, C., Ozcan, F., Papakonstantinou, Y., Cheng, R.: BIRD-INTERACT: Re-imagining Text-to-SQL Evaluation via Lens of Dynamic Interactions. In: The Fourteenth International Conference on Learning Representations (ICLR 2026) (2026). https://proceedings.iclr.cc/paper_files/paper/2026/hash/496b549556509bbb9770bf9d335c5800-Abstract-Conference.html
6. Usbeck, R., Yan, X., Perevalov, A., Jiang, L., Schulz, J., Kraft, A., Möller, C., Huang, J., Reineke, J., Ngonga Ngomo, A.-C., Saleem, M., Both, A.: QALD-10 – The 10th Challenge on Question Answering over Linked Data: Shifting from DBpedia to Wikidata as a KG for KGQA. Semantic Web 15(6), 2193–2207 (2024). https://doi.org/10.3233/SW-233471
7. Dubey, M., Banerjee, D., Abdelkawi, A., Lehmann, J.: LC-QuAD 2.0: A Large Dataset for Complex Question Answering over Wikidata and DBpedia. In: The Semantic Web – ISWC 2019, LNCS, vol. 11779, pp. 69–78. Springer (2019). https://doi.org/10.1007/978-3-030-30796-7_5
8. Wen, L., Xiong, G., Mo, T., Li, B., Li, W., Zhao, W.: CLEAR-KGQA: Clarification-Enhanced Ambiguity Resolution for Knowledge Graph Question Answering. In: 2025 International Joint Conference on Neural Networks (IJCNN), pp. 1–8. IEEE (2025). https://doi.org/10.1109/IJCNN64981.2025.11229206
9. Dang, M.-H., Aimonier-Davat, J., Molli, P., Hartig, O., Skaf-Molli, H., Le Crom, Y.: FedShop: A Benchmark for Testing the Scalability of SPARQL Federation Engines. In: The Semantic Web – ISWC 2023, LNCS, vol. 14266, pp. 285–301. Springer (2023). https://doi.org/10.1007/978-3-031-47243-5_16

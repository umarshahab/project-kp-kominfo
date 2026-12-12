"""
SITUAH Engine
Pipeline inference model Kota Dumai.

Input:
DataFrame hasil preprocessing dan feature engineering.

Output:
Clustering, profiling, rekomendasi, ranking TOPSIS,
dan estimasi kemiskinan simulasi jika memenuhi syarat.
"""

import json
import hashlib
import joblib
import numpy as np
import pandas as pd

from pathlib import Path
from functools import lru_cache


class SituahEngine:

    def __init__(self, deployment_folder=None):

        self.root = (
            Path(deployment_folder)
            if deployment_folder is not None
            else Path(__file__).resolve().parents[1]
        )

        self.models_folder = self.root / "MODELS"

        manifest = json.loads(
            (self.root / "manifest_model.json")
            .read_text(encoding="utf-8")
        )

        self.checksums = {
            r["file"]: r["sha256"]
            for r in manifest["file"]
        }

        self.clustering = self._load("clustering.pkl")
        self.regression = self._load("regression.pkl")
        self.profiling = self._load("profiling.pkl")
        self.recommendation = self._load("recommendation.pkl")
        self.topsis = self._load("topsis.pkl")

        self.fitur = list(self.clustering["fitur"])
        self.kriteria = list(self.topsis["kriteria"])
        self.bobot = np.asarray(
            self.clustering["bobot"], dtype=float
        )

        self.kamus = pd.DataFrame(
            self.profiling["kamus_indikator"]
        ).set_index("fitur")

        self.knowledge = pd.DataFrame(
            self.recommendation["knowledge_base"]
        )

        wilayah = pd.DataFrame(
            json.loads(
                (self.root / "PARAMETERS" / "wilayah.json")
                .read_text(encoding="utf-8")
            )
        )

        kelurahan = wilayah.loc[
            wilayah["kode_wilayah"].str.len().eq(10)
        ]

        self.master = (
            kelurahan.set_index("kode_wilayah")["nama_wilayah"]
            .to_dict()
        )

        if len(self.master) != 36:
            raise ValueError("Master kelurahan tidak lengkap.")

        if len(self.fitur) != 12:
            raise ValueError("Jumlah fitur tidak sesuai model.")

        if self.bobot.shape != (12,):
            raise ValueError("Bobot fitur tidak valid.")

        if not np.isfinite(self.bobot).all() or (
            self.bobot <= 0
        ).any():
            raise ValueError("Bobot fitur tidak valid.")


    # --------------------------------------------------------
    # LOAD MODEL
    # --------------------------------------------------------

    def _load(self, filename):

        path = self.models_folder / filename

        checksum = hashlib.sha256(
            path.read_bytes()
        ).hexdigest()

        if checksum != self.checksums.get(
            f"MODELS/{filename}"
        ):
            raise ValueError(
                f"Checksum model tidak sesuai: {filename}"
            )

        return joblib.load(path)


    # --------------------------------------------------------
    # VALIDASI INPUT
    # --------------------------------------------------------

    def validate_input(
        self,
        data,
        input_tervalidasi=False
    ):

        if input_tervalidasi is not True:
            raise ValueError(
                "Input harus lolos preprocessing, "
                "feature engineering dan validasi indikator."
            )

        df = pd.DataFrame(data).copy()

        required = [
            "tahun",
            "kode_wilayah",
            *self.fitur
        ]

        missing = [
            c for c in required if c not in df.columns
        ]

        if missing:
            raise ValueError(f"Kolom belum tersedia: {missing}")

        if not df["kode_wilayah"].map(
            lambda x: isinstance(x, str)
        ).all():
            raise ValueError(
                "Kode wilayah wajib berupa string."
            )

        tahun = pd.to_numeric(df["tahun"], errors="raise")

        if (
            not np.isfinite(tahun).all()
            or not (tahun == np.floor(tahun)).all()
            or tahun.nunique() != 1
        ):
            raise ValueError(
                "Input harus memuat satu tahun yang valid."
            )

        df["tahun"] = tahun.astype(int)

        if (
            len(df) != 36
            or not df["kode_wilayah"].is_unique
            or set(df["kode_wilayah"]) != set(self.master)
        ):
            raise ValueError(
                "Input harus berisi tepat 36 kelurahan "
                "sesuai master Kota Dumai."
            )

        df[self.fitur] = df[self.fitur].apply(
            pd.to_numeric, errors="raise"
        ).astype(float)

        if not np.isfinite(
            df[self.fitur].to_numpy()
        ).all():
            raise ValueError(
                "Fitur mengandung null atau infinity."
            )

        df["nama_wilayah"] = df["kode_wilayah"].map(
            self.master
        )

        return df.sort_values(
            "kode_wilayah"
        ).reset_index(drop=True)


    # --------------------------------------------------------
    # CLUSTERING
    # --------------------------------------------------------

    def predict_clustering(self, df):

        X = df[self.fitur]

        Z = self.clustering["scaler"].transform(X)
        X_weighted = Z * self.bobot

        model = self.clustering["model"]

        labels = model.predict(X_weighted)

        pca = self.clustering["pca"].transform(
            X_weighted
        )

        hasil = df[
            ["tahun", "kode_wilayah", "nama_wilayah"]
        ].copy()

        hasil["cluster"] = labels.astype(int)

        hasil["kode_cluster"] = [
            self.clustering["label_cluster"][int(c)]
            for c in labels
        ]

        hasil["PC1"] = pca[:, 0]
        hasil["PC2"] = pca[:, 1]

        hasil["flag_z_ekstrem"] = (
            np.abs(Z) > 3
        ).any(axis=1)

        return hasil, Z


    # --------------------------------------------------------
    # PROFILING KEBUTUHAN INDIKATOR
    # --------------------------------------------------------

    @staticmethod
    def kategori_kebutuhan(skor):

        if skor is None or pd.isna(skor):
            return "TIDAK_DINILAI"

        if skor >= 2:
            return "SANGAT_MENONJOL"

        if skor >= 1:
            return "MENONJOL"

        if skor >= 0.5:
            return "PERLU_PERHATIAN"

        return "MONITORING"


    def build_profiling(self, df, Z):

        records = []

        for i, row in df.iterrows():

            for j, fitur in enumerate(self.fitur):

                aturan = self.kamus.loc[fitur]

                arah = int(aturan["arah_kebutuhan"])
                digunakan = bool(aturan["digunakan_skor"])

                z = float(Z[i, j])

                skor = (
                    max(0.0, arah * z)
                    if digunakan else None
                )

                records.append({
                    "tahun": int(row["tahun"]),
                    "kode_wilayah": row["kode_wilayah"],
                    "nama_wilayah": row["nama_wilayah"],
                    "sektor": aturan["sektor"],
                    "fitur": fitur,
                    "nama_indikator":
                        aturan["nama_indikator"],
                    "satuan": aturan["satuan"],
                    "nilai_indikator": float(row[fitur]),
                    "z_score": z,
                    "arah_kebutuhan": arah,
                    "digunakan_skor": digunakan,
                    "skor_kebutuhan": skor,
                    "kategori_kebutuhan":
                        self.kategori_kebutuhan(skor),
                    "flag_z_ekstrem": abs(z) > 3,
                    "status_data": "SIMULASI_TEKNIS"
                })

        indikator = pd.DataFrame(records)

        sektor = (
            indikator.loc[indikator["digunakan_skor"]]
            .groupby(
                ["tahun", "kode_wilayah",
                 "nama_wilayah", "sektor"],
                as_index=False
            )
            .agg(
                skor_kebutuhan_sektor=(
                    "skor_kebutuhan", "mean"
                ),
                jumlah_indikator_dinilai=(
                    "skor_kebutuhan", "count"
                ),
                jumlah_indikator_perhatian=(
                    "skor_kebutuhan",
                    lambda x: int((x >= 0.5).sum())
                )
            )
        )

        sektor["kategori_kebutuhan_sektor"] = (
            sektor["skor_kebutuhan_sektor"]
            .map(self.kategori_kebutuhan)
        )

        profil = sektor.pivot(
            index=["tahun", "kode_wilayah", "nama_wilayah"],
            columns="sektor",
            values="skor_kebutuhan_sektor"
        ).reset_index()

        profil.columns.name = None

        nama_sektor = self.profiling["sektor"]

        profil = profil.rename(columns={
            s: "skor_kebutuhan_" + s.lower()
            for s in nama_sektor
        })

        profil["skor_kebutuhan_multisektor"] = (
            profil[self.kriteria].mean(axis=1)
        )

        def sektor_dominan(row):

            nilai = [
                row["skor_kebutuhan_" + s.lower()]
                for s in nama_sektor
            ]

            terbesar = max(nilai)

            if terbesar < 0.5:
                return "TIDAK_ADA_SEKTOR_MENONJOL"

            return " | ".join(sorted(
                s for s, v in zip(nama_sektor, nilai)
                if v == terbesar
            ))

        profil["sektor_dominan"] = profil.apply(
            sektor_dominan, axis=1
        )

        return indikator, sektor, profil


    # --------------------------------------------------------
    # RULE-BASED RECOMMENDATION
    # --------------------------------------------------------

    def build_recommendation(self, indikator):

        kolom_rule = [
            "fitur",
            "rule_id",
            "operator",
            "ambang",
            "kondisi_indikator",
            "rekomendasi_program",
            "usulan_tindakan",
            "unit_koordinasi_usulan"
        ]

        rules = indikator.merge(
            self.knowledge[kolom_rule],
            on="fitur",
            how="inner",
            validate="many_to_one"
        )

        if not rules["operator"].eq(">=").all():
            raise ValueError("Operator rule belum didukung.")

        rules["rule_terpenuhi"] = (
            rules["skor_kebutuhan"].ge(rules["ambang"])
        )

        rekom = rules.loc[
            rules["rule_terpenuhi"]
        ].copy()

        rekom["tingkat_perhatian"] = (
            rekom["skor_kebutuhan"]
            .map(self.kategori_kebutuhan)
        )

        rekom["urutan_rekomendasi"] = (
            rekom.groupby(
                ["tahun", "kode_wilayah"]
            )["skor_kebutuhan"]
            .rank(ascending=False, method="min")
            .astype(int)
        )

        rekom["id_rekomendasi"] = (
            rekom["tahun"].astype(str)
            + "-" + rekom["kode_wilayah"]
            + "-" + rekom["rule_id"]
        )

        rekom["alasan_rekomendasi"] = [

            (
                f"{r['kondisi_indikator']}. "
                f"Skor kebutuhan {r['skor_kebutuhan']:.4f} "
                f"memenuhi ambang {r['ambang']:.2f}."
            )

            for r in rekom.to_dict("records")
        ]

        rekom["status_rekomendasi"] = (
            "USULAN_SIMULASI_BELUM_DITINJAU"
        )

        rekom["layak_kebijakan_resmi"] = False

        return rekom


    # --------------------------------------------------------
    # TOPSIS
    # --------------------------------------------------------

    def calculate_topsis(self, profil, skenario):

        if skenario not in self.topsis["bobot_skenario"]:
            raise ValueError(f"Skenario tidak tersedia: {skenario}")

        X = profil[self.kriteria].to_numpy(dtype=float)

        bobot = self.topsis["bobot_skenario"][skenario]

        if isinstance(bobot, pd.Series):
            bobot = bobot.reindex(self.kriteria)

        elif isinstance(bobot, dict):
            bobot = [bobot[k] for k in self.kriteria]

        bobot = np.asarray(bobot, dtype=float)

        if (
            bobot.shape != (4,)
            or not np.isfinite(bobot).all()
            or (bobot < 0).any()
            or not np.isclose(bobot.sum(), 1.0)
        ):
            raise ValueError("Bobot TOPSIS tidak valid.")

        norma = np.sqrt((X ** 2).sum(axis=0))

        R = np.divide(
            X, norma,
            out=np.zeros_like(X),
            where=norma != 0
        )

        V = R * bobot

        D_positif = np.linalg.norm(
            V - V.max(axis=0), axis=1
        )

        D_negatif = np.linalg.norm(
            V - V.min(axis=0), axis=1
        )

        denominator = D_positif + D_negatif

        if (denominator == 0).any():
            raise ValueError(
                "TOPSIS tidak dapat membedakan alternatif."
            )

        preferensi = D_negatif / denominator

        hasil = profil[
            ["tahun", "kode_wilayah", "nama_wilayah"]
        ].copy()

        hasil["skenario_bobot"] = skenario
        hasil["D_positif"] = D_positif
        hasil["D_negatif"] = D_negatif
        hasil["nilai_preferensi"] = preferensi

        hasil["peringkat_topsis"] = (
            pd.Series(preferensi.round(12))
            .rank(ascending=False, method="min")
            .astype(int)
        )

        hasil["masuk_top_10"] = (
            hasil["peringkat_topsis"] <= 10
        )

        return hasil


    # --------------------------------------------------------
    # ESTIMASI KEMISKINAN
    # --------------------------------------------------------

    def estimate_poverty(self, tahun, riwayat, valid=False):

        # Kebijakan paket saat ini:
        # Estimasi hanya diizinkan untuk evaluasi 2025.
        # Tahun lain memerlukan validasi terpisah.

        if tahun != 2025:
            return None

        if not isinstance(valid, (bool, np.bool_)):
            return None

        if not valid or riwayat is None:
            return None

        try:
            nilai = float(riwayat)
        except (ValueError, TypeError):
            return None

        if not np.isfinite(nilai) or not 0 <= nilai <= 100:
            return None

        hasil = nilai + self.regression["mean_delta_pp"]

        return float(np.clip(hasil, 0, 100))


    # --------------------------------------------------------
    # PIPELINE UTAMA
    # --------------------------------------------------------

    def run_analysis(
        self,
        data,
        skenario_bobot="BOBOT_SETARA",
        input_tervalidasi=False
    ):

        df = self.validate_input(
            data, input_tervalidasi
        )

        kunci = ["tahun", "kode_wilayah", "nama_wilayah"]

        tahun = int(df["tahun"].iloc[0])

        # 1. Clustering.

        cluster, Z = self.predict_clustering(df)

        # 2. Profiling.

        indikator, sektor, profil = (
            self.build_profiling(df, Z)
        )

        # 3. Rekomendasi.

        rekom = self.build_recommendation(indikator)

        jumlah = rekom.groupby(
            "kode_wilayah"
        ).size()

        profil["jumlah_rekomendasi"] = (
            profil["kode_wilayah"]
            .map(jumlah)
            .fillna(0)
            .astype(int)
        )

        # 4. TOPSIS lima skenario.

        seluruh_ranking = pd.concat([
            self.calculate_topsis(profil, skenario)
            for skenario in self.topsis["bobot_skenario"]
        ], ignore_index=True)

        ranking = seluruh_ranking.loc[
            seluruh_ranking["skenario_bobot"]
            .eq(skenario_bobot)
        ].copy()

        if len(ranking) != 36:
            raise ValueError("Skenario bobot tidak valid.")

        # 5. Integrasi hasil.

        analisis = profil.merge(
            cluster,
            on=kunci,
            validate="one_to_one"
        ).merge(
            ranking,
            on=kunci,
            validate="one_to_one"
        )

        # 6. Estimasi kemiskinan.

        hasil_estimasi = []

        for row in df.to_dict("records"):

            estimasi = self.estimate_poverty(
                tahun,
                row.get(
                    "rasio_kemiskinan_tahun_sebelumnya_pct"
                ),
                row.get("riwayat_valid", False)
            )

            hasil_estimasi.append({
                "kode_wilayah": row["kode_wilayah"],
                "estimasi_kemiskinan_pct": estimasi
            })

        analisis = analisis.merge(
            pd.DataFrame(hasil_estimasi),
            on="kode_wilayah",
            validate="one_to_one"
        )

        analisis["status_estimasi"] = np.where(
            analisis["estimasi_kemiskinan_pct"].notna(),
            "ESTIMASI_EVALUASI_SIMULASI",
            "ESTIMASI_TIDAK_DIHASILKAN"
        )

        # Flag ekstrem merupakan diagnostik parsial.
        # Flag perbandingan Ward belum direproduksi.

        analisis["perlu_tinjau_profil"] = [
            True if flag else None
            for flag in analisis["flag_z_ekstrem"]
        ]

        analisis["status_peninjauan_profil"] = (
            "DIAGNOSTIK_PARSIAL"
        )

        analisis["status_data"] = "SIMULASI_TEKNIS"
        analisis["layak_kebijakan_resmi"] = False

        # 7. Gabungkan ranking pada rekomendasi.

        rekom = rekom.merge(
            analisis[
                [
                    "tahun",
                    "kode_wilayah",
                    "peringkat_topsis",
                    "nilai_preferensi",
                    "kode_cluster",
                    "perlu_tinjau_profil"
                ]
            ],
            on=["tahun", "kode_wilayah"],
            validate="many_to_one"
        )

        analisis = analisis.sort_values([
            "peringkat_topsis",
            "kode_wilayah"
        ]).reset_index(drop=True)

        rekom = rekom.sort_values([
            "peringkat_topsis",
            "kode_wilayah",
            "urutan_rekomendasi",
            "rule_id"
        ]).reset_index(drop=True)

        return {
            "metadata": {
                "nama_sistem": "SITUAH",
                "tahun": tahun,
                "skenario_bobot": skenario_bobot,
                "jumlah_kelurahan": len(analisis),
                "jumlah_rekomendasi": len(rekom),
                "status_data": "SIMULASI_TEKNIS",
                "diagnostik_profil_lengkap": False,
                "layak_kebijakan_resmi": False
            },
            "analisis": analisis,
            "indikator": indikator,
            "sektor": sektor,
            "rekomendasi": rekom,
            "ranking_skenario": seluruh_ranking
        }


# ============================================================
# FUNGSI PUBLIK UNTUK BACKEND
# ============================================================

@lru_cache(maxsize=1)
def get_engine():
    return SituahEngine()


def run_analysis(
    data,
    skenario_bobot="BOBOT_SETARA",
    input_tervalidasi=False
):

    return get_engine().run_analysis(
        data,
        skenario_bobot=skenario_bobot,
        input_tervalidasi=input_tervalidasi
    )

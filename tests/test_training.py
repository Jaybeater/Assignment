"""Kiểm tra dữ liệu đầu vào và khả năng nạp lại pipeline đã huấn luyện."""

import csv  # Nhập csv để đọc/ghi CSV cho dữ liệu kiểm thử.
import pickle  # Nhập pickle để nạp lại pipeline đã lưu để kiểm tra.
import tempfile  # Nhập tempfile để tạo tài nguyên tạm và tránh sửa dữ liệu thật.
import unittest  # Nhập unittest để khai báo lớp test và các phép kiểm tra kết quả.
from unittest.mock import patch  # Theo dõi dữ liệu gửi vào bước chọn tham số mà vẫn fit mô hình thật.
from pathlib import Path  # Nhập pathlib để xây dựng đường dẫn file tạm bằng Path.

import train_model  # Nhập train_model để gọi các hàm huấn luyện cần kiểm thử.
from sklearn.feature_extraction.text import TfidfVectorizer  # Nhập sklearn.feature_extraction.text để vector hóa độc lập để kiểm tra trùng đặc trưng.


class TrainingTests(unittest.TestCase):  # Nhóm bài kiểm thử dữ liệu và pipeline phân loại mức ưu tiên.
    def test_dataset_contract(self):  # Kiểm tra hàm đọc CSV, số lượng mẫu và đủ ba nhãn ưu tiên.
        self.assertTrue(callable(getattr(train_model, "load_dataset", None)))  # Kiểm tra điều kiện đúng.
        rows = train_model.load_dataset(train_model.DATASET_PATH)  # Đọc dữ liệu thật của dự án bằng hàm cần kiểm thử.
        self.assertEqual(len(rows), 900)  # Kiểm tra hai giá trị bằng nhau; kết quả mong đợi là 900.
        self.assertEqual({row["priority"] for row in rows}, {"High", "Medium", "Low"})  # Kiểm tra hai giá trị bằng nhau.

    def test_training_pipeline_roundtrip_and_unseen_examples(self):  # Huấn luyện trong thư mục tạm, nạp lại pickle và thử ba mô tả mới.
        self.assertTrue(callable(getattr(train_model, "train", None)))  # Kiểm tra điều kiện đúng.
        with tempfile.TemporaryDirectory() as directory:  # Tạo thư mục tạm và tự xóa sau test để không ghi đè model/dataset thật.
            output = Path(directory) / "priority_model.pkl"  # Chọn file đầu ra model trong thư mục kiểm thử tạm.
            metrics = train_model.train(train_model.DATASET_PATH, output)  # Huấn luyện pipeline thật và nhận báo cáo đánh giá để kiểm tra.
            self.assertGreaterEqual(metrics["accuracy"], 0.8)  # Kiểm tra kết quả lớn hơn hoặc bằng ngưỡng 0.8.
            self.assertEqual(metrics["source_rows"], 900)  # Kiểm tra hai giá trị bằng nhau; kết quả mong đợi là 900.
            self.assertEqual(metrics["train_rows"] + metrics["test_rows"], metrics["usable_rows"])  # Kiểm tra hai giá trị bằng nhau.
            self.assertLessEqual(abs(metrics["test_rows"] - metrics["usable_rows"] * .2), 1)  # Kiểm tra kết quả không vượt quá ngưỡng 1.
            with output.open("rb") as stream:  # Mở file pickle vừa huấn luyện ở chế độ đọc nhị phân.
                model = pickle.load(stream)  # Nạp lại pipeline để kiểm tra file đã lưu có thể dự đoán được.
            self.assertEqual(model.predict([  # Kiểm tra hai giá trị bằng nhau.
                "Giao hỏa tốc 10 laptop cho khách VIP khai trương ngày mai",  # Mô tả thử nghiệm có yêu cầu giao hỏa tốc, kỳ vọng nhãn High.
                "Đặt 5 bàn phím cho văn phòng, giao tiêu chuẩn trong 3 ngày làm việc",  # Mô tả giao tiêu chuẩn, kỳ vọng nhãn Medium.
                "Mua phụ kiện giá rẻ, không gấp, giao tiết kiệm tuần sau cũng được",  # Mô tả không gấp và chấp nhận giao muộn, kỳ vọng nhãn Low.
            ]).tolist(), ["High", "Medium", "Low"])  # Đổi mảng dự đoán thành list rồi so với ba nhãn mong đợi theo đúng thứ tự.

    def test_near_duplicates_do_not_cross_holdout(self):  # Câu gần trùng không được chia sang hai tập khác nhau.
        from sklearn.feature_extraction.text import HashingVectorizer
        rows = train_model.load_dataset(train_model.DATASET_PATH)
        x_train, x_test, _, _ = train_model.split_samples(rows)
        # Hashing không cần fit nên không học vocabulary/IDF từ tập test.
        vectorizer = HashingVectorizer(n_features=2**18, alternate_sign=False,
                                      strip_accents="unicode", ngram_range=(1, 2))
        similarities = vectorizer.transform(x_train) @ vectorizer.transform(x_test).T
        self.assertLess(float(similarities.max()), 0.85)

    def test_training_reports_cv_and_train_test_gap(self):  # Báo cáo phải có bằng chứng đánh giá ngoài điểm test đơn lẻ.
        captured = {}  # Ghi lại đầu vào của GridSearchCV để kiểm tra holdout không lọt vào bước chọn tham số.
        original_fit = train_model.GridSearchCV.fit
        def observe_fit(search, x, y, **kwargs):
            captured["samples"], captured["folds"] = list(x), search.cv
            return original_fit(search, x, y, **kwargs)  # Vẫn huấn luyện thật, chỉ quan sát ở ranh giới train/tuning.
        with tempfile.TemporaryDirectory() as directory, patch.object(train_model.GridSearchCV, "fit", observe_fit):
            metrics = train_model.train(model_path=Path(directory) / "model.pkl")
        _, heldout, _, _ = train_model.split_samples(train_model.load_dataset(train_model.DATASET_PATH))
        self.assertFalse(set(captured["samples"]) & set(heldout))  # Không dùng các mẫu holdout để chọn C/min_df.
        from sklearn.feature_extraction.text import HashingVectorizer
        hasher = HashingVectorizer(n_features=2**18, alternate_sign=False, strip_accents="unicode", ngram_range=(1, 2))
        for fit_indices, validation_indices in captured["folds"]:
            fit_vectors = hasher.transform([captured["samples"][i] for i in fit_indices])
            validation_vectors = hasher.transform([captured["samples"][i] for i in validation_indices])
            self.assertLess(float((fit_vectors @ validation_vectors.T).max()), 0.85)  # Câu gần trùng cũng không lọt qua hai phía của CV.
        for field in ("train_accuracy", "test_accuracy", "train_f1_macro", "test_f1_macro",
                      "train_test_gap", "cv_f1_macro_mean", "cv_f1_macro_std", "cv_folds",
                      "best_params", "train_groups", "test_groups", "evaluation_note"):
            self.assertIn(field, metrics)
        self.assertAlmostEqual(metrics["train_test_gap"], metrics["train_accuracy"] - metrics["test_accuracy"])
        self.assertGreaterEqual(metrics["cv_folds"], 2)
        self.assertTrue(all(0 <= score <= 1 for score in metrics["cv_f1_macro_scores"]))
        self.assertLessEqual(metrics["best_params"]["classifier__C"], 1.0)
        self.assertEqual(metrics["accuracy"], metrics["test_accuracy"])

    def test_invalid_csv_rejected(self):  # Kiểm tra CSV thiếu cột bị từ chối thay vì tiếp tục huấn luyện.
        self.assertTrue(callable(getattr(train_model, "load_dataset", None)))  # Kiểm tra điều kiện đúng.
        with tempfile.TemporaryDirectory() as directory:  # Tạo thư mục tạm và tự xóa sau test để không ghi đè model/dataset thật.
            path = Path(directory) / "bad.csv"  # Tạo đường dẫn CSV cố ý sai cấu trúc trong thư mục tạm.
            path.write_text("product_description,priority\nTest,High\n", encoding="utf-8")  # Ghi CSV chỉ có hai cột để kiểm tra yêu cầu đủ năm cột.
            with self.assertRaises(ValueError):  # Yêu cầu đoạn code bên trong phải báo ValueError; không báo lỗi thì test thất bại.
                train_model.load_dataset(path)  # Thử đọc CSV không hợp lệ để xác nhận hàm kiểm tra sẽ từ chối.

    def test_train_test_have_no_equivalent_feature_vectors(self):  # Kiểm tra tập train và test không có cặp vector đặc trưng tương đương.
        self.assertTrue(callable(getattr(train_model, "split_samples", None)))  # Kiểm tra điều kiện đúng.
        rows = train_model.load_dataset(train_model.DATASET_PATH)  # Đọc dữ liệu thật của dự án bằng hàm cần kiểm thử.
        x_train, x_test, _, _ = train_model.split_samples(rows)  # Lấy mô tả train/test sau khi chia, bỏ qua hai danh sách nhãn ở test này.
        # Tính độc lập bằng vectorizer chỉ trong test để phát hiện mẫu trùng đặc trưng.
        vectorizer = TfidfVectorizer(strip_accents="unicode", ngram_range=(1, 2), sublinear_tf=True)  # Tạo vectorizer độc lập nhưng cùng cấu hình để phát hiện trùng đặc trưng.
        train_vectors = vectorizer.fit_transform(x_train)  # Học vocabulary/IDF trên train rồi tạo vector cho các mẫu train.
        test_vectors = vectorizer.transform(x_test)  # Biến đổi tập test bằng vocabulary/IDF đã học từ train.
        cosine = (train_vectors @ test_vectors.T).toarray()  # Tính độ tương đồng cosine giữa các vector TF-IDF đã chuẩn hóa L2.
        self.assertLess(float(cosine.max()), 1 - 1e-10)  # Kiểm tra kết quả nhỏ hơn ngưỡng.

    def test_conflicting_labels_rejected(self):  # Kiểm tra cùng một mô tả nhưng nhãn mâu thuẫn sẽ báo lỗi.
        self.assertTrue(callable(getattr(train_model, "load_dataset", None)))  # Kiểm tra điều kiện đúng.
        with tempfile.TemporaryDirectory() as directory:  # Tạo thư mục tạm và tự xóa sau test để không ghi đè model/dataset thật.
            path = Path(directory) / "conflict.csv"  # Chọn đường dẫn cho CSV chứa nhãn mâu thuẫn.
            with path.open("w", newline="", encoding="utf-8") as stream:  # Mở CSV tạm ở chế độ ghi UTF-8, để csv quản lý xuống dòng.
                writer = csv.writer(stream)  # Tạo bộ ghi các dòng dữ liệu CSV.
                writer.writerow(["order_id", "customer_name", "product_description", "priority", "status"])  # Ghi tiêu đề đủ năm cột đúng yêu cầu.
                writer.writerows([[1, "A", "Mô tả giống nhau", "High", "Pending"],  # Ghi mẫu thứ nhất mang nhãn High.
                                 [2, "B", "Mô tả giống nhau", "Low", "Pending"]])  # Ghi mẫu cùng mô tả nhưng nhãn Low để tạo tình huống mâu thuẫn.
            with self.assertRaises(ValueError):  # Yêu cầu đoạn code bên trong phải báo ValueError; không báo lỗi thì test thất bại.
                train_model.load_dataset(path)  # Thử đọc CSV không hợp lệ để xác nhận hàm kiểm tra sẽ từ chối.


if __name__ == "__main__":  # Chỉ chạy test tự động khi thực thi trực tiếp file này.
    unittest.main()  # Khám phá và chạy các test trong file, in báo cáo kết quả.

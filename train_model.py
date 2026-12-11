import argparse  # Nhập argparse để đọc tham số chương trình từ dòng lệnh.
import csv  # Nhập csv để đọc/ghi dữ liệu dạng bảng CSV.
import hashlib  # Nhập hashlib để tính mã băm để nhận diện file dữ liệu huấn luyện.
import json  # Nhập json để chuyển đổi giữa dữ liệu Python và JSON.
import logging  # Nhập logging để ghi nhật ký hoạt động và lỗi.
import pickle  # Nhập pickle để lưu và nạp pipeline ML dạng nhị phân.
from collections import Counter  # Nhập collections để đếm số lần xuất hiện bằng Counter.
from pathlib import Path  # Nhập pathlib để xử lý đường dẫn file bằng Path.

import numpy as np  # Xử lý chỉ số và thống kê kết quả cross-validation.
from scipy.sparse.csgraph import connected_components  # Gom các câu gần trùng thành nhóm liên thông.
import sklearn  # Nhập sklearn để đọc phiên bản thư viện học máy đang dùng.
from sklearn.feature_extraction.text import HashingVectorizer, TfidfVectorizer  # Nhập sklearn.feature_extraction.text để biến văn bản thành đặc trưng TF-IDF.
from sklearn.linear_model import LogisticRegression  # Nhập sklearn.linear_model để huấn luyện bộ phân loại LogisticRegression.
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score  # Nhập sklearn.metrics để đánh giá mô hình bằng accuracy, báo cáo và ma trận nhầm lẫn.
from sklearn.model_selection import GridSearchCV, StratifiedGroupKFold  # Nhập sklearn.model_selection để chia dữ liệu thành tập train và tập test.
from sklearn.pipeline import Pipeline  # Nhập sklearn.pipeline để ghép tiền xử lý và bộ phân loại thành pipeline.

BASE_DIR = Path(__file__).resolve().parent  # Lấy đường dẫn tuyệt đối tới thư mục chứa file hiện tại.
DATASET_PATH = BASE_DIR / "data" / "orders_dataset.csv"  # Xác định đường dẫn mặc định của file dữ liệu huấn luyện CSV.
MODEL_PATH = BASE_DIR / "model" / "priority_model.pkl"  # Xác định file lưu pipeline phân loại mức ưu tiên đã huấn luyện.
RANDOM_STATE = 42  # Cố định seed để có thể tái lập cách chia và kết quả huấn luyện.
SIMILARITY_THRESHOLD = 0.85  # Câu có độ tương đồng bề mặt từ ngưỡng này được giữ cùng nhóm.
HASH_FEATURES = 2**18  # Kích thước vector hashing chỉ dùng để nhận diện câu gần trùng.
LABELS = ["High", "Medium", "Low"]  # Cố định ba nhãn và thứ tự hiển thị trong báo cáo đánh giá.
logger = logging.getLogger(__name__)  # Tạo logger theo tên module huấn luyện.


def load_dataset(path: Path) -> list[dict]:  # Đọc CSV, kiểm tra dữ liệu và loại mô tả trùng.
    """Kiểm tra cấu trúc, bỏ mô tả trùng và từ chối nhãn mâu thuẫn."""
    columns = {"order_id", "customer_name", "product_description", "priority", "status"}  # Khai báo năm tên cột mà bộ dữ liệu phải có.
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:  # Đọc CSV tiếng Việt, xử lý được BOM; để thư viện csv quản lý xuống dòng.
        reader = csv.DictReader(stream)  # Đọc từng dòng CSV thành dict có khóa là tên cột.
        if set(reader.fieldnames or []) != columns:  # Kiểm tra tập tên cột của file khớp các cột yêu cầu.
            raise ValueError("CSV phải có đúng 5 cột theo đề Assignment.")  # Phát sinh lỗi với thông báo cụ thể để dừng xử lý dữ liệu không hợp lệ.
        rows = []  # Chuẩn bị danh sách chứa những dòng dữ liệu hợp lệ.
        seen = {}  # Lưu mô tả đã chuẩn hóa và nhãn tương ứng để phát hiện trùng/mâu thuẫn.
        ids = set()  # Lưu các mã đơn đã gặp để kiểm tra tính duy nhất.
        for line, row in enumerate(reader, start=2):  # Duyệt dữ liệu, bắt đầu đếm từ dòng 2 vì dòng 1 là tiêu đề CSV.
            if None in row or any(value is None or not value.strip() for value in row.values()):  # Phát hiện dòng thừa/thiếu cột hoặc có ô trống.
                raise ValueError(f"Dòng {line}: thiếu dữ liệu hoặc sai số cột.")  # Phát sinh lỗi với thông báo cụ thể để dừng xử lý dữ liệu không hợp lệ.
            row = {key: value.strip() for key, value in row.items()}  # Loại bỏ khoảng trắng hai đầu từng giá trị trong dòng dữ liệu.
            if not row["order_id"].isdigit() or int(row["order_id"]) <= 0 or row["order_id"] in ids:  # Kiểm tra mã đơn gồm chữ số, lớn hơn 0 và chưa xuất hiện trong file.
                raise ValueError(f"Dòng {line}: order_id phải là số nguyên dương duy nhất.")  # Phát sinh lỗi với thông báo cụ thể để dừng xử lý dữ liệu không hợp lệ.
            ids.add(row["order_id"])  # Ghi nhận mã đơn để kiểm tra các dòng tiếp theo.
            if row["priority"] not in LABELS:  # Kiểm tra nhãn mục tiêu thuộc ba mức ưu tiên cho phép.
                raise ValueError(f"Dòng {line}: priority không hợp lệ.")  # Phát sinh lỗi với thông báo cụ thể để dừng xử lý dữ liệu không hợp lệ.
            if row["status"] not in {"Pending", "Processing", "Completed"}:  # Kiểm tra trạng thái trong CSV thuộc các giá trị hợp lệ.
                raise ValueError(f"Dòng {line}: status không hợp lệ.")  # Phát sinh lỗi với thông báo cụ thể để dừng xử lý dữ liệu không hợp lệ.
            # Không để cùng một mô tả lọt vào cả train và test, gây điểm số ảo.
            key = " ".join(row["product_description"].casefold().split())  # Chuẩn hóa chữ hoa/thường và khoảng trắng để so sánh mô tả trùng.
            if key in seen:  # Kiểm tra mô tả đã xuất hiện ở dòng trước hay chưa.
                if seen[key] != row["priority"]:  # Phát hiện hai dòng cùng mô tả nhưng gán nhãn khác nhau.
                    raise ValueError(f"Dòng {line}: cùng mô tả nhưng có nhãn mâu thuẫn.")  # Phát sinh lỗi với thông báo cụ thể để dừng xử lý dữ liệu không hợp lệ.
                continue  # Bỏ phần xử lý còn lại của lượt hiện tại và chuyển sang lượt lặp tiếp theo.
            seen[key] = row["priority"]  # Ghi nhận nhãn của mô tả chưa gặp trước đó.
            rows.append(row)  # Thêm dòng dữ liệu hợp lệ, không trùng mô tả vào danh sách.
    counts = Counter(row["priority"] for row in rows)  # Đếm số mẫu thuộc mỗi mức ưu tiên sau khi loại trùng mô tả.
    if set(counts) != set(LABELS) or min(counts.values()) < 5:  # Yêu cầu đủ ba lớp, mỗi lớp có ít nhất năm mẫu khác nhau.
        raise ValueError("Dữ liệu cần đủ 3 lớp và ít nhất 5 mô tả khác nhau mỗi lớp.")  # Phát sinh lỗi với thông báo cụ thể để dừng xử lý dữ liệu không hợp lệ.
    return rows  # Trả danh sách dữ liệu đã kiểm tra và loại mô tả trùng.


def make_vectorizer(min_df: int = 2) -> TfidfVectorizer:  # Tạo cấu hình vector hóa dùng trong pipeline.
    return TfidfVectorizer(  # Các thống kê vocabulary/IDF chỉ được học trong mỗi lần fit trên train.
        strip_accents="unicode", ngram_range=(1, 2), sublinear_tf=True,  # Giữ cả từ đơn và cụm hai từ như “không gấp”.
        min_df=min_df, max_features=5000,  # Bỏ từ quá hiếm và giới hạn số đặc trưng để giảm học thuộc.
    )


def prepare_samples(rows: list[dict]) -> tuple[list[str], list[str]]:  # Loại trùng đặc trưng trước khi chia dữ liệu.
    analyze = make_vectorizer().build_analyzer()  # Analyzer chưa fit nên không học vocabulary hay IDF từ test.
    unique = {}  # Giữ một mẫu đại diện cho mỗi dạng token/ngram.
    for row in rows:  # Xử lý từng dòng đã qua bước kiểm tra CSV.
        signature = tuple(sorted(Counter(analyze(row["product_description"])).items()))  # Nhận diện câu tạo cùng đặc trưng.
        if not signature:  # Văn bản không có token sẽ không tạo được tín hiệu cho mô hình.
            raise ValueError("Có mô tả không chứa từ hợp lệ để vector hóa.")
        previous = unique.get(signature)  # Tìm mô tả đã gặp có cùng đặc trưng.
        if previous is not None and previous["priority"] != row["priority"]:  # Không chấp nhận nhãn mâu thuẫn.
            raise ValueError("Có mô tả tương đương sau vector hóa nhưng nhãn mâu thuẫn.")
        unique.setdefault(signature, row)  # Không nhân trọng số cho các mẫu trùng nhau.
    descriptions = [row["product_description"] for row in unique.values()]  # Đầu vào X chỉ gồm mô tả đơn.
    priorities = [row["priority"] for row in unique.values()]  # Đầu ra y là mức ưu tiên.
    return descriptions, priorities


def build_similarity_groups(descriptions: list[str]) -> np.ndarray:  # Gom câu gần trùng mà không sử dụng nhãn ưu tiên.
    hasher = HashingVectorizer(  # Hashing không cần fit: không học vocabulary/IDF từ tập test.
        n_features=HASH_FEATURES, alternate_sign=False, strip_accents="unicode", ngram_range=(1, 2),
    )
    vectors = hasher.transform(descriptions)  # Chuẩn hóa L2 mặc định để tích vô hướng là cosine similarity.
    graph = (vectors @ vectors.T).tocsr()  # So sánh bề mặt văn bản; phù hợp quy mô dataset hiện tại.
    graph.data = (graph.data >= SIMILARITY_THRESHOLD).astype(float)  # Chỉ giữ cạnh giữa những câu đủ giống nhau.
    graph.eliminate_zeros()  # Loại bỏ các cạnh dưới ngưỡng khỏi ma trận thưa.
    _, groups = connected_components(graph, directed=False)  # Cả chuỗi câu gần trùng được giữ chung một nhóm.
    return groups  # Mã nhóm chỉ dùng để chia dữ liệu, không phải đặc trưng đưa vào classifier.


def split_sample_indices(descriptions: list[str], priorities: list[str], groups: np.ndarray) -> tuple:  # Tách holdout theo nhóm.
    for label in LABELS:  # Mỗi lớp cần đủ nhóm độc lập để chia năm phần.
        count = len({int(group) for group, priority in zip(groups, priorities) if priority == label})
        if count < 5:  # Không chuyển sang chia ngẫu nhiên vì có thể làm lọt câu gần trùng sang test.
            raise ValueError(f"Lớp {label} cần ít nhất 5 nhóm mô tả khác nhau; hiện có {count}.")
    splitter = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=RANDOM_STATE)  # Khoảng 80% train/20% test, giữ nhóm.
    train_indices, test_indices = next(splitter.split(descriptions, priorities, groups))  # Chọn cố định fold đầu, không chọn theo điểm test.
    for indices in (train_indices, test_indices):  # Kiểm tra cả train và test vẫn chứa đủ ba nhãn.
        if {priorities[index] for index in indices} != set(LABELS):
            raise ValueError("Chưa chia được đủ 3 lớp theo nhóm. Cần thêm các nhóm mô tả đa dạng hơn.")
    return train_indices, test_indices


def split_samples(rows: list[dict]) -> tuple:  # Giữ giao diện hàm cũ để các bài kiểm thử và công cụ khác vẫn dùng được.
    descriptions, priorities = prepare_samples(rows)  # Loại các mẫu trùng đặc trưng.
    groups = build_similarity_groups(descriptions)  # Nhận diện những câu gần trùng còn lại.
    train_indices, test_indices = split_sample_indices(descriptions, priorities, groups)  # Chia một lần theo nhóm.
    return ([descriptions[i] for i in train_indices], [descriptions[i] for i in test_indices],
            [priorities[i] for i in train_indices], [priorities[i] for i in test_indices])


def train(dataset_path: Path = DATASET_PATH, model_path: Path = MODEL_PATH) -> dict:  # Tinh chỉnh trên train và đánh giá holdout riêng.
    rows = load_dataset(dataset_path)  # Giữ nguyên CSV gốc, chỉ làm sạch trong bộ nhớ.
    descriptions, priorities = prepare_samples(rows)  # Loại mẫu tương đương đặc trưng.
    groups = build_similarity_groups(descriptions)  # Gom câu gần trùng trước khi tách holdout.
    train_indices, test_indices = split_sample_indices(descriptions, priorities, groups)  # Holdout không tham gia chọn tham số.
    x_train, x_test = [descriptions[i] for i in train_indices], [descriptions[i] for i in test_indices]
    y_train, y_test = [priorities[i] for i in train_indices], [priorities[i] for i in test_indices]
    train_groups, test_groups = groups[train_indices], groups[test_indices]  # Giữ nhóm cho bước cross-validation bên trong train.
    min_groups = min(len({int(g) for g, y in zip(train_groups, y_train) if y == label}) for label in LABELS)
    cv_folds = min(5, min_groups)  # Không yêu cầu số fold lớn hơn số nhóm độc lập của lớp ít nhóm nhất.
    if cv_folds < 2:  # Cross-validation cần ít nhất hai phần độc lập.
        raise ValueError("Tập train cần ít nhất 2 nhóm độc lập mỗi lớp để cross-validation.")
    cv = StratifiedGroupKFold(n_splits=cv_folds, shuffle=True, random_state=RANDOM_STATE)  # Nhóm không được lẫn giữa train/validation.
    cv_splits = list(cv.split(x_train, y_train, train_groups))  # Chỉ chia trên tập train, hoàn toàn không dùng holdout.
    for fit_indices, validation_indices in cv_splits:  # Tránh đánh giá một fold thiếu lớp gây hiểu nhầm.
        for indices in (fit_indices, validation_indices):
            if {y_train[i] for i in indices} != set(LABELS):
                raise ValueError("Một fold thiếu lớp ưu tiên; cần thêm nhóm dữ liệu trước khi train.")
    pipeline = Pipeline([  # Vectorizer nằm trong pipeline nên mỗi fold chỉ fit trên phần train của fold đó.
        ("tfidf", make_vectorizer()),
        ("classifier", LogisticRegression(max_iter=2000, random_state=RANDOM_STATE)),  # Logistic Regression dùng regularization L2 mặc định.
    ])
    search = GridSearchCV(  # Chọn tham số bằng F1 macro để ba lớp có vai trò ngang nhau.
        pipeline, {"classifier__C": [0.1, 0.3, 1.0], "tfidf__min_df": [2, 3]},  # C nhỏ hơn làm regularization mạnh hơn.
        scoring="f1_macro", cv=cv_splits, n_jobs=1, refit=True, return_train_score=True, error_score="raise",
    )
    search.fit(x_train, y_train)  # Chỉ học và chọn tham số trên train; khi hòa điểm, grid ưu tiên C nhỏ trước.
    model = search.best_estimator_  # Pipeline tốt nhất đã được refit trên toàn bộ tập train.
    train_predictions, predictions = model.predict(x_train), model.predict(x_test)  # Holdout chỉ được dùng để báo cáo sau chọn model.
    train_accuracy = accuracy_score(y_train, train_predictions)  # Đánh giá khả năng khớp dữ liệu đã học.
    test_accuracy = accuracy_score(y_test, predictions)  # Đánh giá dữ liệu giữ riêng ngoài quá trình chọn tham số.
    cv_scores = [float(search.cv_results_[f"split{i}_test_score"][search.best_index_]) for i in range(cv_folds)]
    metrics = {  # Lưu đủ thông tin để so sánh train, cross-validation và test.
        "accuracy": float(test_accuracy), "train_accuracy": float(train_accuracy), "test_accuracy": float(test_accuracy),
        "train_f1_macro": float(f1_score(y_train, train_predictions, labels=LABELS, average="macro")),
        "test_f1_macro": float(f1_score(y_test, predictions, labels=LABELS, average="macro")),
        "train_test_gap": float(train_accuracy - test_accuracy),  # Chênh lệch lớn là tín hiệu cần kiểm tra thêm, không phải kết luận tự động.
        "cv_f1_macro_scores": cv_scores, "cv_f1_macro_mean": float(np.mean(cv_scores)), "cv_f1_macro_std": float(np.std(cv_scores)),
        "cv_train_f1_macro_mean": float(search.cv_results_["mean_train_score"][search.best_index_]),
        "cv_folds": cv_folds, "best_params": search.best_params_,
        "split_method": "StratifiedGroupKFold", "similarity_threshold": SIMILARITY_THRESHOLD,
        "train_groups": len(set(train_groups.tolist())), "test_groups": len(set(test_groups.tolist())),
        "train_rows": len(x_train), "test_rows": len(x_test), "source_rows": len(rows),
        "usable_rows": len(descriptions), "equivalent_rows_removed": len(rows) - len(descriptions),
        "class_counts": dict(Counter(priorities)), "train_class_counts": dict(Counter(y_train)), "test_class_counts": dict(Counter(y_test)),
        "random_state": RANDOM_STATE, "sklearn_version": sklearn.__version__,
        "dataset_sha256": hashlib.sha256(Path(dataset_path).read_bytes()).hexdigest(),  # Đối chiếu đúng phiên bản dataset.
        "classification_report": classification_report(y_test, predictions, labels=LABELS, output_dict=True, zero_division=0),
        "confusion_matrix_labels": LABELS, "confusion_matrix": confusion_matrix(y_test, predictions, labels=LABELS).tolist(),
        "evaluation_note": "Gom nhóm chỉ phát hiện câu gần trùng về từ/ngram, không bảo đảm tách hết mẫu câu hay ngữ nghĩa tương đương. "
                           "Điểm cao trên CSV hiện có chưa chứng minh nhận diện tốt đơn hàng thực tế; cần tập đánh giá bên ngoài có nhãn đã kiểm chứng.",
    }
    model_path = Path(model_path)  # Chuẩn hóa đường dẫn xuất mô hình.
    model_path.parent.mkdir(parents=True, exist_ok=True)  # Tạo thư mục đích nếu chưa có.
    with model_path.open("wb") as stream:  # Lưu cả vectorizer và classifier, backend không cần đổi cách nạp.
        pickle.dump(model, stream, protocol=pickle.HIGHEST_PROTOCOL)
    model_path.with_suffix(".metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info("Train=%s, test=%s; train accuracy=%.2f%%; test accuracy=%.2f%%; CV F1=%.4f +/- %.4f",
                len(x_train), len(x_test), train_accuracy * 100, test_accuracy * 100, np.mean(cv_scores), np.std(cv_scores))
    logger.info("Tham số được chọn: %s", search.best_params_)  # Không ép điểm test giảm để tạo cảm giác đã hết overfitting.
    if train_accuracy - test_accuracy > 0.05:  # Ngưỡng gợi ý để người học xem lại độ chênh train/test.
        logger.warning("Train/test chênh hơn 5 điểm phần trăm. Cần kiểm tra thêm khả năng khái quát.")
    if test_accuracy >= 0.99:  # Dataset theo mẫu có thể rất dễ, nên tránh diễn giải 100% thành bảo đảm thực tế.
        logger.warning("Điểm test rất cao trên CSV hiện có; cần kiểm tra thêm mô tả thực tế chưa dùng để tinh chỉnh.")
    return metrics


if __name__ == "__main__":  # Chạy huấn luyện khi gọi trực tiếp file này.
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    parser = argparse.ArgumentParser(description="Huấn luyện phân loại đơn hàng với đánh giá theo nhóm và cross-validation.")
    parser.add_argument("--dataset", type=Path, default=DATASET_PATH)  # Cho phép dùng CSV khác mà không sửa code.
    parser.add_argument("--output", type=Path, default=MODEL_PATH)  # Cho phép chọn vị trí lưu pipeline.
    args = parser.parse_args()  # Đọc tham số dòng lệnh.
    result = train(args.dataset, args.output)  # Train và lưu mô hình cùng báo cáo.
    print(f"Train accuracy: {result['train_accuracy']:.2%}")
    print(f"Test accuracy: {result['test_accuracy']:.2%}")
    print(f"Cross-validation F1 macro: {result['cv_f1_macro_mean']:.4f} +/- {result['cv_f1_macro_std']:.4f}")
    print(f"Tham số: {result['best_params']}")
    print(f"Model: {args.output}")

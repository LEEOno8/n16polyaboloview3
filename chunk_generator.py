import re
import json
import os
import time
import shutil

# --- 配置 ---
INPUT_FILENAME = "1201_final_polyabolo__shapes.txt"  # 你的输入文件名
OUTPUT_BASE_DIR = "web_data_dist"  # 所有输出文件夹的总目录
SHAPES_PER_CHUNK = 100000  # 每一个 json 文件包含 10万 个图形
SHAPES_PER_DATASET = 10000000  # 每一个文件夹（对应一个Github Repo）包含 1000万 个图形


# ------------

def parse_shape_blocks(lines):
    """
    解析图形数据的辅助函数 (保持不变)
    """
    shape_blocks = []
    pattern = re.compile(r'(\d+),(\d+),(\d+)')
    full_line = " ".join(lines)
    matches = pattern.findall(full_line)

    for match in matches:
        shape_blocks.append({
            'x': int(match[0]),
            'y': int(match[1]),
            'type': int(match[2])
        })
    return shape_blocks


def write_chunk(index, data, data_dir):
    """ 写入单个 chunk JSONL 文件 """
    output_filename = os.path.join(data_dir, f"chunk_{index}.json")
    try:
        with open(output_filename, 'w', encoding='utf-8') as f:
            for shape in data:
                json.dump(shape, f, separators=(',', ':'))
                f.write('\n')
    except IOError as e:
        print(f"错误: 无法写入文件 {output_filename}: {e}")


def write_info_file(folder_path, total_in_set, total_chunks, start_id, end_id):
    """ 为每个分集写入 info.json，包含 ID 范围信息 """
    info_filename = os.path.join(folder_path, "info.json")
    try:
        with open(info_filename, 'w', encoding='utf-8') as f:
            json.dump({
                "total_shapes": total_in_set,
                "shapes_per_chunk": SHAPES_PER_CHUNK,
                "total_chunks": total_chunks,
                "id_start": start_id,
                "id_end": end_id
            }, f, indent=4)
        print(f"  -> 已生成索引: {info_filename} (ID范围: {start_id} - {end_id})")
    except IOError as e:
        print(f"错误: 无法写入 info 文件: {e}")


def generate_chunks(input_file, output_base, shapes_per_chunk, shapes_per_dataset):
    print(f"--- 开始大规模数据分割 ---")
    print(f"输入: {input_file}")
    print(f"策略: 每 {shapes_per_chunk:,} 个图形一个文件，每 {shapes_per_dataset:,} 个图形一个文件夹。")

    # 全局计数器
    global_shape_count = 0

    # 当前 Dataset (文件夹) 的状态
    dataset_index = 1
    current_dataset_shapes = 0
    current_dataset_chunks = 0
    current_chunk_data = []

    # ID 范围追踪
    dataset_start_id = 1

    # 准备第一个输出目录
    current_output_dir = os.path.join(output_base, f"part_{dataset_index}")
    current_chunks_dir = os.path.join(current_output_dir, "chunks")
    if os.path.exists(current_output_dir):
        shutil.rmtree(current_output_dir)  # 清理旧数据以防冲突
    os.makedirs(current_chunks_dir, exist_ok=True)

    current_shape_lines = []
    start_time = time.time()

    try:
        with open(input_file, 'r', encoding='utf-8') as f_in:
            for line in f_in:
                line = line.strip()

                # 识别分隔符逻辑
                is_separator = False
                if not line or line.startswith("Shape #") or line.startswith("[Total Unique"):
                    is_separator = True

                if is_separator:
                    if current_shape_lines:
                        # --- 处理一个图形 ---
                        blocks = parse_shape_blocks(current_shape_lines)
                        if blocks:
                            global_shape_count += 1
                            current_dataset_shapes += 1

                            # 注意：虽然我们在分割文件夹，但在 JSON 里保留全局唯一的 ID
                            shape_data = {"id": global_shape_count, "blocks": blocks}
                            current_chunk_data.append(shape_data)

                            # 1. 检查 Chunk 是否满了 (写入小文件)
                            if len(current_chunk_data) >= shapes_per_chunk:
                                current_dataset_chunks += 1
                                write_chunk(current_dataset_chunks, current_chunk_data, current_chunks_dir)
                                current_chunk_data = []  # 清空缓存

                            # 2. 检查 Dataset 是否满了 (切换文件夹)
                            if current_dataset_shapes >= shapes_per_dataset:
                                # A. 写入当前 Dataset 剩余的数据（如果有）
                                if current_chunk_data:
                                    current_dataset_chunks += 1
                                    write_chunk(current_dataset_chunks, current_chunk_data, current_chunks_dir)
                                    current_chunk_data = []

                                # B. 生成当前 Dataset 的 info.json
                                write_info_file(
                                    current_output_dir,
                                    current_dataset_shapes,
                                    current_dataset_chunks,
                                    dataset_start_id,
                                    global_shape_count
                                )

                                print(f"完成文件夹: part_{dataset_index} (包含 {current_dataset_shapes} 个图形)")

                                # C. 准备下一个 Dataset 的环境
                                dataset_index += 1
                                current_dataset_shapes = 0
                                current_dataset_chunks = 0
                                dataset_start_id = global_shape_count + 1

                                current_output_dir = os.path.join(output_base, f"part_{dataset_index}")
                                current_chunks_dir = os.path.join(current_output_dir, "chunks")
                                os.makedirs(current_chunks_dir, exist_ok=True)

                        current_shape_lines = []  # 重置行缓存

                elif not line.startswith("["):
                    current_shape_lines.append(line)

            # --- 文件读取结束，处理残留数据 ---

            # 处理最后一个仍在内存中的图形
            if current_shape_lines:
                blocks = parse_shape_blocks(current_shape_lines)
                if blocks:
                    global_shape_count += 1
                    current_dataset_shapes += 1
                    shape_data = {"id": global_shape_count, "blocks": blocks}
                    current_chunk_data.append(shape_data)

            # 处理最后一个 Dataset 中剩余的 chunk 数据
            if current_chunk_data:
                current_dataset_chunks += 1
                write_chunk(current_dataset_chunks, current_chunk_data, current_chunks_dir)

            # 为最后一个文件夹生成 info.json
            if current_dataset_shapes > 0:
                write_info_file(
                    current_output_dir,
                    current_dataset_shapes,
                    current_dataset_chunks,
                    dataset_start_id,
                    global_shape_count
                )
                print(f"完成文件夹: part_{dataset_index} (包含 {current_dataset_shapes} 个图形)")
            else:
                # 如果最后一个文件夹是空的（正好整除的情况），删除它
                if os.path.exists(current_output_dir):
                    os.rmdir(current_output_dir)

    except FileNotFoundError:
        print(f"错误: 输入文件 '{input_file}' 未找到。")
        return

    end_time = time.time()
    print(f"\n--- 处理完成 ---")
    print(f"总计处理图形: {global_shape_count:,}")
    print(f"生成了 {dataset_index} 个数据分集文件夹。")
    print(f"总耗时: {end_time - start_time:.2f} 秒")


if __name__ == "__main__":
    generate_chunks(INPUT_FILENAME, OUTPUT_BASE_DIR, SHAPES_PER_CHUNK, SHAPES_PER_DATASET)
import cv2
import numpy as np
import ezdxf
import sys
from shapely.geometry import Polygon


# Глобальные переменные для хранения результатов обработки
processed_contours = []
binary_preview = None

def update_image(x):
    global processed_contours, binary_preview
    
    # 1. Читаем значения ползунков
    blur_val = cv2.getTrackbarPos('Blur (Grain)', 'Tuning')
    if blur_val % 2 == 0: blur_val += 1 # Размытие должно быть нечетным
        
    thresh_val = cv2.getTrackbarPos('Threshold', 'Tuning')
    morph_val = cv2.getTrackbarPos('Clean (Morph)', 'Tuning')
    simplify_val = cv2.getTrackbarPos('Simplify', 'Tuning') / 10000.0
    min_area = cv2.getTrackbarPos('Min Area', 'Tuning')

    # 2. Обработка изображения
    # Размытие для удаления шума/зерна
    work_img = cv2.medianBlur(gray, blur_val) if blur_val > 1 else gray.copy()
    
    # Перевод в Ч/Б
    _, binary_result = cv2.threshold(work_img, thresh_val, 255, cv2.THRESH_BINARY)
    
    # Морфологическая чистка (убирает мелкий мусор)
    if morph_val > 0:
        kernel = np.ones((morph_val, morph_val), np.uint8)
        binary_result = cv2.morphologyEx(binary_result, cv2.MORPH_OPEN, kernel)
        binary_result = cv2.morphologyEx(binary_result, cv2.MORPH_CLOSE, kernel)

    # 3. Поиск контуров
    # RETR_CCOMP находит и внешние границы, и "дырки" внутри
    contours, _ = cv2.findContours(binary_result, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    
    # Подготовка окна предпросмотра
    preview = cv2.cvtColor(binary_result, cv2.COLOR_GRAY2BGR)
    processed_contours = []
    
    for cnt in contours:
        # Фильтр по площади
        if cv2.contourArea(cnt) > min_area:
            # Упрощение линии (делает её гладкой для CAD)
            epsilon = simplify_val * cv2.arcLength(cnt, True)
            approx = cv2.approxPolyDP(cnt, epsilon, True)
            
            processed_contours.append(approx)


            # --- ПРОВЕРКА НА САМОПЕРЕСЕЧЕНИЕ ---
            # Превращаем точки OpenCV в формат для Shapely [(x1,y1), (x2,y2)...]
            pts = approx.reshape(-1, 2)
            if len(pts) >= 3:
                poly = Polygon(pts)
                
                if poly.is_valid:
                    # Контур правильный - рисуем зеленым
                    color = (0, 255, 0) 
                    processed_contours.append(approx)
                else:
                    # Контур пересекает сам себя - рисуем красным и толще
                    color = (0, 0, 255) 
                    # Мы не добавляем его в список для сохранения, чтобы не портить DXF
                
                cv2.drawContours(preview, [approx], -1, color, 1)

    binary_preview = preview
    cv2.imshow('Tuning', preview)




# --- Инициализация ---
img_name = 'image.jpg' # Имя вашего файла
img = cv2.imread(img_name)

if img is None:
    print(f"Ошибка: Не удалось найти файл {img_name} в папке со скриптом!")
    sys.exit()

gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

# Создание окна и интерфейса
cv2.namedWindow('Tuning', cv2.WINDOW_NORMAL)
cv2.resizeWindow('Tuning', 800, 900)

# Ползунки: Название, Окно, Мин, Макс, Функция
cv2.createTrackbar('Blur (Grain)', 'Tuning', 3, 25, update_image)
cv2.createTrackbar('Threshold', 'Tuning', 127, 255, update_image)
cv2.createTrackbar('Clean (Morph)', 'Tuning', 1, 15, update_image)
cv2.createTrackbar('Simplify', 'Tuning', 15, 200, update_image)
cv2.createTrackbar('Min Area', 'Tuning', 100, 2000, update_image)

print("\nИНСТРУКЦИЯ:")
print("1. Двигайте ползунки. Зеленые линии - это будущий вектор.")
print("2. 'Blur' убирает зерно, 'Simplify' делает линии плавными для Компаса.")
print("3. Нажмите 'S' для сохранения в DXF.")
print("4. Нажмите 'ESC' для выхода.")

# Первый запуск
update_image(0)

while True:
    key = cv2.waitKey(1) & 0xFF
    if key == 27: # ESC
        break
    if key == ord('s') or key == ord('ы'):
        print("\nЭкспорт в DXF...")
        
        # Создаем DXF в формате R12 (самый стабильный для Компаса)
        doc = ezdxf.new('R12')
        msp = doc.modelspace()
        scale = 0.1 # 1 пиксель = 0.1 мм
        saved_count = 0

        for cnt in processed_contours:
            # Преобразуем массив точек
            pts = cnt.reshape(-1, 2)
            points = [(float(p[0]) * scale, -float(p[1]) * scale) for p in pts]

            # Удаление дубликатов точек (Компас их не переваривает)
            clean_points = []
            if len(points) > 0:
                clean_points.append(points[0])
                for i in range(1, len(points)):
                    if points[i] != points[i-1]:
                        clean_points.append(points[i])

            # Сохраняем только замкнутые контуры (минимум 3 точки)
            if len(clean_points) >= 3:
                # Добавляем как полилинию
                msp.add_polyline2d(clean_points, dxfattribs={'closed': True})
                saved_count += 1
        
        filename = "result_for_kompas.dxf"
        doc.saveas(filename)
        print(f"Сохранено {saved_count} контуров в файл: {filename}")
        break

cv2.destroyAllWindows()
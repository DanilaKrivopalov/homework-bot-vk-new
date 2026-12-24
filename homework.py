import logging
import os
import sys
import time

import requests
import vk_api
from dotenv import load_dotenv


load_dotenv()


PRACTICUM_TOKEN = os.getenv('PRACTICUM_TOKEN')
VK_TOKEN = os.getenv('VK_TOKEN')
VK_USER_ID = os.getenv('VK_USER_ID')

RETRY_PERIOD = 600
ENDPOINT = 'https://practicum.yandex.ru/api/user_api/homework_statuses/'
HEADERS = {'Authorization': f'OAuth {PRACTICUM_TOKEN}'}


logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[logging.StreamHandler(sys.stdout)]
)


HOMEWORK_VERDICTS = {
    'approved': 'Работа проверена: ревьюеру всё понравилось. Ура!',
    'reviewing': 'Работа взята на проверку ревьюером.',
    'rejected': 'Работа проверена: у ревьюера есть замечания.'
}


def check_tokens():
    """Проверить наличие обязательных переменных окружения."""
    return all([PRACTICUM_TOKEN, VK_TOKEN, VK_USER_ID])


def send_message(vk, message):
    """Отправить сообщение пользователю через ВК."""
    try:
        vk.messages.send(
            user_id=VK_USER_ID,
            message=message,
            random_id=0
        )
        logging.debug('Сообщение успешно отправлено.')
    except Exception as error:
        logging.error(f'Ошибка при отправке сообщения: {error}')
        raise


def get_api_answer(timestamp):
    """Получить ответ API Яндекс практикума."""
    try:
        response = requests.get(
            ENDPOINT,
            headers=HEADERS,
            params={'from_date': timestamp}
        )

        if response.status_code != 200:
            raise requests.RequestException(
                f'API вернул статус {response.status_code}'
            )

        response.raise_for_status()

    except requests.RequestException as error:
        raise ConnectionError(
            f'Ошибка при запросе к API Практикума: {error}'
        ) from error

    return response.json()


def check_response(response):
    """Проверить корректность ответа API."""
    if not isinstance(response, dict):
        raise TypeError('Ответ API должен быть словарём.')

    required_keys = ('homeworks', 'current_date')

    for key in required_keys:
        if key not in response:
            raise KeyError(f'В ответе API отсутствует ключ: {key}')

    if not isinstance(response['homeworks'], list):
        raise TypeError('Значение homeworks должно быть списком.')

    if type(response['current_date']) is not int:
        raise TypeError('Значение current_date должно быть числом.')

    return response['homeworks']


def parse_status(homework):
    """Сформировать сообщение об изменении статуса домашней работы."""
    if not isinstance(homework, dict):
        raise TypeError('Данные домашней работы должны быть словарём.')

    homework_name = homework.get('homework_name')
    if not homework_name:
        raise ValueError('В домашней работе отсутствует название.')

    status = homework.get('status')
    if status not in HOMEWORK_VERDICTS:
        raise ValueError(f'Неизвестный статус домашней работы: {status}')

    verdict = HOMEWORK_VERDICTS[status]

    return (
        f'Изменился статус проверки работы "{homework_name}". '
        f'{verdict}'
    )


def process_homeworks(vk, homeworks, previous_error):
    """Обработать список домашних заданий."""
    if not homeworks:
        logging.debug('Новых домашних работ нет.')
        return None

    current_error = None

    for homework in homeworks:
        try:
            message = parse_status(homework)
        except (TypeError, ValueError) as error:
            current_error = handle_error(
                vk, error, previous_error
            )
            previous_error = current_error
            continue

        try:
            send_message(vk, message)
        except Exception:
            logging.error('Не удалось отправить уведомление в VK.')

    return current_error


def handle_error(vk, error, previous_error):
    """Обработать ошибку и отправить уведомление при необходимости."""
    message = f'Сбой в работе программы: {error}'

    logging.error(message)

    if message != previous_error:
        try:
            send_message(vk, message)
        except Exception:
            logging.error(
                'Не удалось отправить уведомление об ошибке.'
            )

    return message


def main():
    """Основная логика работы бота."""
    if not check_tokens():
        logging.critical('Отсутствуют обязательные переменные окружения.')
        raise SystemExit('Проверьте настройки переменных окружения.')

    vk_session = vk_api.VkApi(token=VK_TOKEN)
    vk = vk_session.get_api()

    timestamp = int(time.time())
    error_message = None

    while True:
        try:
            response = get_api_answer(timestamp)
            homeworks = check_response(response)
            timestamp = response['current_date']

            error_message = process_homeworks(
                vk, homeworks, error_message
            )

        except Exception as error:
            error_message = handle_error(
                vk, error, error_message
            )

        finally:
            time.sleep(RETRY_PERIOD)


if __name__ == '__main__':
    main()

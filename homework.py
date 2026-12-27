import logging
import os
import sys
import time
from http import HTTPStatus

import requests
import vk_api
from dotenv import load_dotenv

from exceptions import APIResponseError


load_dotenv()


PRACTICUM_TOKEN = os.getenv('PRACTICUM_TOKEN')
VK_TOKEN = os.getenv('VK_TOKEN')
VK_USER_ID = os.getenv('VK_USER_ID')

RETRY_PERIOD = 600
ENDPOINT = 'https://practicum.yandex.ru/api/user_api/homework_statuses/'
HEADERS = {'Authorization': f'OAuth {PRACTICUM_TOKEN}'}


logging.basicConfig(
    level=logging.DEBUG,
    format=(
        '%(asctime)s [%(levelname)s] '
        '%(funcName)s:%(lineno)d - %(message)s'
    ),
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(
            f'{__file__}.log',
            encoding='utf-8'
        )
    ]
)


HOMEWORK_VERDICTS = {
    'approved': 'Работа проверена: ревьюеру всё понравилось. Ура!',
    'reviewing': 'Работа взята на проверку ревьюером.',
    'rejected': 'Работа проверена: у ревьюера есть замечания.'
}


def check_tokens():
    """Проверить наличие обязательных переменных окружения."""
    tokens = (
        ('PRACTICUM_TOKEN', PRACTICUM_TOKEN),
        ('VK_TOKEN', VK_TOKEN),
        ('VK_USER_ID', VK_USER_ID),
    )

    missing_tokens = []

    for token_name, token_value in tokens:
        if not token_value:
            logging.critical(
                f'Отсутствует обязательная переменная: {token_name}'
            )
            missing_tokens.append(token_name)

    if missing_tokens:
        raise RuntimeError(
            'Не заданы обязательные переменные окружения: '
            f'{", ".join(missing_tokens)}'
        )


def send_message(vk, message):
    """Отправить сообщение пользователю через ВК."""
    try:
        vk.messages.send(
            user_id=VK_USER_ID,
            message=message,
            random_id=0
        )
    except Exception as error:
        logging.error(f'Ошибка при отправке сообщения: {error}')
        return False

    logging.debug('Сообщение успешно отправлено.')
    return True


def get_api_answer(timestamp):
    """Получить ответ API Яндекс Практикума."""
    request_params = {
        'url': ENDPOINT,
        'headers': HEADERS,
        'params': {'from_date': timestamp}
    }

    logging.debug(
        'Отправляем запрос на {url} с параметрами {params}'.format(
            **request_params
        )
    )

    try:
        response = requests.get(**request_params)
    except requests.RequestException as error:
        raise ConnectionError(
            (
                'Ошибка при запросе к API Практикума: '
                'адрес {url}, параметры {params}. '
                'Причина: {error}'
            ).format(**request_params, error=error)
        ) from error

    if response.status_code != HTTPStatus.OK:
        raise APIResponseError(
            f'API вернул код {response.status_code}: '
            f'{response.reason}. Ответ сервера: {response.text}'
        )

    return response.json()


def check_response(response):
    """Проверить корректность ответа API."""
    if not isinstance(response, dict):
        raise TypeError('Ответ API должен быть словарём.')

    if 'homeworks' not in response:
        raise KeyError('В ответе API отсутствует ключ: homeworks')

    homeworks = response['homeworks']

    if not isinstance(homeworks, list):
        raise TypeError('Значение homeworks должно быть списком.')

    return homeworks


def parse_status(homework):
    """Сформировать сообщение об изменении статуса домашней работы."""
    if not isinstance(homework, dict):
        raise TypeError('Данные домашней работы должны быть словарём.')

    homework_name = homework.get('homework_name')
    if not homework_name:
        raise ValueError('В домашней работе отсутствует название.')

    status = homework.get('status')
    if status not in HOMEWORK_VERDICTS:
        raise ValueError(
            f'Получен неожиданный статус домашней работы: {status}'
        )

    verdict = HOMEWORK_VERDICTS[status]

    return (
        f'Изменился статус проверки работы "{homework_name}". '
        f'{verdict}'
    )


def main():
    """Основная логика бота."""
    check_tokens()

    vk_session = vk_api.VkApi(token=VK_TOKEN)
    vk = vk_session.get_api()

    timestamp = int(time.time())
    previous_message = ''

    while True:
        try:
            response = get_api_answer(timestamp)
            homeworks = check_response(response)

            if not homeworks:
                logging.debug('Новых домашних работ нет.')
                continue

            homework = homeworks[0]
            current_message = parse_status(homework)

            if (
                current_message != previous_message
                and send_message(vk, current_message)
            ):
                previous_message = current_message
                timestamp = response.get('current_date', timestamp)

        except Exception as error:
            current_message = f'Сбой в работе программы: {error}'
            logging.exception(current_message)

            if (
                current_message != previous_message
                and send_message(vk, current_message)
            ):
                previous_message = current_message

        finally:
            time.sleep(RETRY_PERIOD)


if __name__ == '__main__':
    main()

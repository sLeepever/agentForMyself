import os
import httpx
from dotenv import load_dotenv

load_dotenv()

GEO_URL = os.getenv("QWEATHER_BASE_URL")+"/geo/v2/city/lookup"
WEATHER_URL = os.getenv("QWEATHER_BASE_URL")+"/v7/weather/now"
FORECAST_URL = os.getenv("QWEATHER_BASE_URL")+"/v7/weather/3d"


def _get_api_key() -> str:
    # TODO: 用 os.getenv 读取 "QWEATHER_API_KEY"
    # 如果为空，raise ValueError 提示用户没有设置环境变量
    apiKey = os.getenv("QWEATHER_API_KEY")
    if apiKey == None:
        raise ValueError("QWEATHER_API_KEY未设置")
    return apiKey



async def lookup_location(city_name: str) -> dict:
    api_key = _get_api_key()

    async with httpx.AsyncClient() as client:
        resp = await client.get(GEO_URL, params={"location": city_name, "key": api_key}, timeout=10)
        resp.raise_for_status()
        data = resp.json()

    if data["code"] != "200":
        raise RuntimeError(f"城市查询失败，code={data['code']}，请确认城市名是否正确")

    loc = data["location"][0]
    return {
        "id":   loc["id"],
        "name": loc["name"],
        "adm2": loc["adm2"],
        "adm1": loc["adm1"],
    }


async def _get_current_weather(location: str) -> dict:
    # 第一步：调 lookup_location 拿到 loc（包含 id、name 等）
    # TODO
    loc = await lookup_location(city_name=location)
    api_key = _get_api_key()

    # TODO: 用 httpx.AsyncClient 向 WEATHER_URL 发 GET 请求
    # 需要传：location=loc["id"], key=api_key
    async with httpx.AsyncClient() as client:
        resp = await client.get(WEATHER_URL, params={"location": loc["id"], "key": api_key},timeout = 10)
        resp.raise_for_status()
        data = resp.json()

    if data["code"] != "200":
        raise RuntimeError(f"天气查询失败，code={data['code']}，请确认城市id是否正确")


    # TODO: 同样检查 data["code"] == "200"

    now = data["now"]
    return{
        "location": f"{loc['adm1']}{loc['adm2']}{loc['name']}",
        "temp": now["temp"],
        "feelsLike": now["feelsLike"],
        "text": now["text"],
        "windDir": now["windDir"],
        "humidity": now["humidity"]
    }


async def _get_weather_forecast(location: str, days: int = 3) -> dict:
    loc= await lookup_location(city_name=location)
    api_key = _get_api_key()

    async with httpx.AsyncClient() as client:
        resp = await client.get(FORECAST_URL, params={"location": loc["id"], "key": api_key},timeout = 10)
        resp.raise_for_status()
        data = resp.json()

        if data["code"] != "200":
            raise RuntimeError(f"天气查询失败，code={data['code']}，请确认城市id是否正确")

        forecast= data["daily"]

        return {
                "location": f"{loc['adm1']}{loc['adm2']}{loc['name']}",
                "daily": [{"date": d["fxDate"], "tempMax": d["tempMax"], "tempMin": d["tempMin"],"textDay": d["textDay"], "humidity": d["humidity"]}
                            for d in forecast]

            }



if __name__ == "__main__":
    import asyncio

    result = asyncio.run(_get_current_weather("广州白云"))
    print(result)
    result2 = asyncio.run(_get_weather_forecast("广州白云"))
    print(result2)


def register(mcp) -> None:
    """注册天气相关工具"""
    import json

    @mcp.tool()
    async def get_current_weather(location: str) -> str:
        """获取指定城市的实时天气，包括温度、体感温度、天气状况、风向风力、湿度。

        Args:
            location: 城市名称，支持中文，如"北京"、"广州白云"、"成都"
        """
        result = await _get_current_weather(location)
        return json.dumps(result, ensure_ascii=False)

    @mcp.tool()
    async def get_forecast_weather(location: str) -> str:
        """获取指定城市的天气预报，包括日期、天气状况、最高温度、最低温度、相对湿度。

        Args:
            location: 城市名称，支持中文，如"北京"、"广州白云"、"成都"
        """
        result = await _get_weather_forecast(location)
        return json.dumps(result, ensure_ascii=False)

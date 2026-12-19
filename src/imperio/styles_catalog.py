"""Catálogo de canales, estilos visuales con previsualización SVG, nichos/ideas y voces para ImperioPro."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from html import escape as _html_escape
from pathlib import Path
from typing import Any


@dataclass
class ChannelPreset:
    """Configuración persistente de un canal/estilo en ImperioPro."""

    id: str
    name: str
    voice_label: str
    voice_id: str
    seconds_per_scene: int
    style_lock: str
    is_custom: bool = False
    has_character: bool = False
    category: str = "Educativo"
    character_hint: str = ""
    preview_kind: str = ""

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        preview_jpg = Path(__file__).resolve().parent / "web" / "static" / "previews" / f"{self.id}.jpg"
        data["preview_url"] = (
            f"/api/imperio/style-preview/{self.id}.jpg"
            if preview_jpg.exists()
            else f"/api/imperio/style-preview/{self.id}.svg"
        )
        return data


DEFAULT_CHANNELS: tuple[ChannelPreset, ...] = (
    ChannelPreset(
        id="pildora-cientifica-pastel",
        name="Píldora Científica Pastel",
        voice_label="Narradora",
        voice_id="es-ES-ElviraNeural",
        seconds_per_scene=5,
        has_character=True,
        category="Salud y Ciencia",
        character_hint=(
            "Cute clean 2D crimson red rounded pill-shaped scientist character wearing a crisp white lab coat, "
            "expressive large clean cartoon eyes, smooth uniform outline"
        ),
        preview_kind="pill_lab",
        style_lock=(
            "clean flat 2D educational science cartoon illustration, soft pastel lab backdrop in pale mint and cream, "
            "smooth uniform outlines, expressive minimalist proportions, soft ambient studio lighting, no deformed faces, no text, no watermarks"
        ),
    ),
    ChannelPreset(
        id="codigo-c-infografia",
        name="CÓDIGO C - Infografía Clínica",
        voice_label="Narrador",
        voice_id="es-ES-AlvaroNeural",
        seconds_per_scene=5,
        has_character=False,
        category="Salud y Finanzas",
        preview_kind="clean_infographic",
        style_lock=(
            "ultra-clean modern minimalist product and comparison editorial illustration on soft off-white studio backdrop, "
            "crisp geometric icons and clean physical props, high clarity commercial lighting, balanced grid, no random gibberish text, no watermarks"
        ),
    ),
    ChannelPreset(
        id="infografia-amarilla-viral",
        name="Infografía Amarilla Viral",
        voice_label="Narradora",
        voice_id="es-MX-DaliaNeural",
        seconds_per_scene=4,
        has_character=False,
        category="Psicología y Salud",
        preview_kind="yellow_brain",
        style_lock=(
            "bold bright canary-yellow flat editorial explainer illustration, stylized clean brain and lightbulb visual metaphors, "
            "crisp ink lines, cheerful vibrant sky-blue accents, clean studio composition, no gibberish text, no watermarks"
        ),
    ),
    ChannelPreset(
        id="2d-stickman-taller",
        name="2D Stickman Taller",
        voice_label="Narrador",
        voice_id="es-MX-JorgeNeural",
        seconds_per_scene=4,
        has_character=True,
        category="Educativo y Carros",
        character_hint="Clean expressive 2D white stick-figure host in royal blue overalls with expressive round eyes and simple gloves",
        preview_kind="stickman_workshop",
        style_lock=(
            "clean modern 2D animated explainer scene, rich detailed workshop background, crisp black outlines and warm soft shading, "
            "harmonious proportions, clear visual comedy storytelling, no text, no watermarks"
        ),
    ),
    ChannelPreset(
        id="mascota-2d-explicativa",
        name="Mascota 2D Explicativa",
        voice_label="Narrador",
        voice_id="es-CO-GonzaloNeural",
        seconds_per_scene=5,
        has_character=True,
        category="Salud y Finanzas",
        character_hint="Friendly round white mascot character wearing a cobalt hoodie and clean sneakers, simple clean eyes",
        preview_kind="mascot_jar",
        style_lock=(
            "crisp clean 2D whiteboard & soft gray vector cartoon illustration, vibrant contrasting prop colors, "
            "smooth uniform line weight, friendly uncluttered composition, no text, no watermarks"
        ),
    ),
    ChannelPreset(
        id="explainer-ilustrado-calido",
        name="Explainer Ilustrado Cálido",
        voice_label="Narrador",
        voice_id="es-ES-AlvaroNeural",
        seconds_per_scene=5,
        has_character=False,
        category="Salud y Desarrollo Personal",
        preview_kind="warm_explainer",
        style_lock=(
            "warm editorial storybook & educational digital illustration, amber morning sunlight, teal sweater and warm cream paper texture, "
            "well-proportioned human figures and clear foreground props, no distorted hands, no text, no watermarks"
        ),
    ),
    ChannelPreset(
        id="vector-medico-pastel",
        name="Vector Médico Pastel",
        voice_label="Narradora",
        voice_id="es-ES-ElviraNeural",
        seconds_per_scene=5,
        has_character=True,
        category="Salud y Ciencia",
        character_hint="Friendly soft pastel doctor character wearing a clean white medical coat and stethoscope",
        preview_kind="medical_pastel",
        style_lock=(
            "clean scientific medical vector illustration, soft mint sky-blue and blush pastel palette, "
            "clear modern clinic scenery and visual metaphors without labels, smooth gradients, no text"
        ),
    ),
    ChannelPreset(
        id="2d-basico-didactico",
        name="2D Básico Didáctico",
        voice_label="Narrador",
        voice_id="es-MX-JorgeNeural",
        seconds_per_scene=5,
        has_character=True,
        category="Educativo",
        character_hint="Minimal clean white round-headed 2D teacher figure in crisp navy shirt standing in front of an explainer screen",
        preview_kind="basic_2d",
        style_lock=(
            "minimalist clean 2D educational vector illustration, soft light-gray background with subtle pastel accent props, "
            "clean crisp contours, zero clutter, no text, no watermarks"
        ),
    ),
    ChannelPreset(
        id="didactico-realismo-montana",
        name="Didáctico Realismo Nocturno",
        voice_label="Narrador",
        voice_id="es-ES-AlvaroNeural",
        seconds_per_scene=5,
        has_character=False,
        category="Motivación y Viajes",
        preview_kind="mountain_dawn",
        style_lock=(
            "dramatic cinematic documentary photography, lone silhouette figure on misty indigo alpine peak, crisp 35mm lens, "
            "crimson and cobalt atmosphere, rich contrast and natural textures, no text, no watermarks"
        ),
    ),
    ChannelPreset(
        id="3d-relajado-editorial",
        name="3D Relajado Editorial",
        voice_label="Narradora",
        voice_id="es-MX-DaliaNeural",
        seconds_per_scene=5,
        has_character=False,
        category="Espiritualidad y Calma",
        preview_kind="warm_lamp_reader",
        style_lock=(
            "cozy stylized 3D animated film still, warm amber table lamp glow at dusk, soft bookshelves backdrop, "
            "expressive balanced facial features, shallow depth of field 35mm lens, no text, no watermarks"
        ),
    ),
    ChannelPreset(
        id="claymation-3d",
        name="Claymation 3D",
        voice_label="Narradora",
        voice_id="es-MX-DaliaNeural",
        seconds_per_scene=4,
        has_character=True,
        category="Entretenimiento y Salud",
        character_hint="Handcrafted stop-motion clay figure with soft rounded features, cozy knit sweater, tactile thumbprint clay texture",
        preview_kind="claymation",
        style_lock=(
            "tactile stop-motion claymation diorama photography, soft warm tabletop key light, subtle handcrafted polymer clay texture, "
            "miniature wooden furniture, cozy cinematic shallow depth of field, no text, no watermarks"
        ),
    ),
    ChannelPreset(
        id="fieltro-culinario-kawaii",
        name="Fieltro Culinario Kawaii",
        voice_label="Narradora",
        voice_id="es-MX-DaliaNeural",
        seconds_per_scene=4,
        has_character=True,
        category="Salud y Entretenimiento",
        character_hint="Adorable soft needle-felted wool puppy mascot with dark button eyes and tiny cozy apron",
        preview_kind="felt_kawaii",
        style_lock=(
            "macro stop-motion needle-felted wool diorama, soft diffused warm tabletop lighting, tactile fuzzy wool fibers, "
            "warm beige kitchen and studio tones, shallow depth of field, no text"
        ),
    ),
    ChannelPreset(
        id="vintage-foto-retro",
        name="Vintage Foto Retro",
        voice_label="Narrador",
        voice_id="es-ES-AlvaroNeural",
        seconds_per_scene=5,
        has_character=True,
        category="Historias Narradas",
        character_hint="Archival black-and-white studio portrait photograph integrated cleanly with dramatic deep crimson backdrop",
        preview_kind="vintage_collage",
        style_lock=(
            "editorial mixed-media documentary still, archival high-contrast black-and-white portrait paired with rich crimson velvet "
            "and warm copper metallic lighting, 35mm editorial collage look, no text, no watermarks"
        ),
    ),
    ChannelPreset(
        id="webtoon-educativo-coreano",
        name="Webtoon Educativo Coreano",
        voice_label="Narradora",
        voice_id="es-ES-ElviraNeural",
        seconds_per_scene=4,
        has_character=True,
        category="Ciencia y Psicología",
        character_hint="Clean Korean manhwa protagonist in casual modern attire, neat dark hair, natural well-drawn face",
        preview_kind="webtoon",
        style_lock=(
            "clean Korean webtoon digital illustration, crisp colored lineart, soft gradient cel shading, "
            "modern futuristic studio setting with glowing cyan hologram accents, balanced proportions, no text"
        ),
    ),
    ChannelPreset(
        id="anatomia-tecnica",
        name="Anatomía Técnica",
        voice_label="Narrador",
        voice_id="es-ES-AlvaroNeural",
        seconds_per_scene=5,
        has_character=False,
        category="Salud y Ciencia",
        preview_kind="anatomy_clean",
        style_lock=(
            "clean scientific anatomical & mechanical cutaway illustration on crisp white studio paper, "
            "precise thin ink technical lines, soft teal and muted steel highlights, educational diagram aesthetic, no random text"
        ),
    ),
    ChannelPreset(
        id="realismo-cinematografico-nocturno",
        name="Realismo Cinematográfico Nocturno",
        voice_label="Narrador",
        voice_id="es-ES-AlvaroNeural",
        seconds_per_scene=5,
        has_character=False,
        category="Documental Misterio",
        preview_kind="noir_night",
        style_lock=(
            "photorealistic neo-noir night cinematography, 35mm anamorphic lens f/2.0, cold cyan CRT glow and amber streetlights, "
            "wet asphalt reflections, fine 35mm film grain, natural human realism, no text, no watermarks"
        ),
    ),
    ChannelPreset(
        id="nerum-realismo-lujo-dorado",
        name="NERUM - Realismo Lujo Dorado",
        voice_label="Narrador",
        voice_id="es-ES-AlvaroNeural",
        seconds_per_scene=5,
        has_character=False,
        category="Finanzas y Lujo",
        preview_kind="luxury_gold",
        style_lock=(
            "ultra-sharp luxury editorial photography, 50mm f/1.8 lens, warm champagne gold key light against obsidian marble shadows, "
            "architectural symmetry, subtle film grain, no text"
        ),
    ),
    ChannelPreset(
        id="vector-financiero-minimalista",
        name="Vector Financiero Minimalista",
        voice_label="Narrador",
        voice_id="es-ES-AlvaroNeural",
        seconds_per_scene=5,
        has_character=False,
        category="Finanzas y Negocios",
        preview_kind="finance_vector",
        style_lock=(
            "clean modern flat editorial vector illustration, stylized architectural vault buildings, crisp upward growth objects "
            "and minimalist desk scenes, soft teal slate and warm cream palette, smooth uniform geometry, no distorted faces, no text, no watermarks"
        ),
    ),
    ChannelPreset(
        id="pixar-cozy-3d",
        name="Pixar Cozy 3D",
        voice_label="Narradora",
        voice_id="es-MX-DaliaNeural",
        seconds_per_scene=4,
        has_character=True,
        category="Historias y Familia",
        character_hint="Warm expressive stylized 3D animated protagonist with balanced proportions and friendly cozy wardrobe",
        preview_kind="pixar_3d",
        style_lock=(
            "stylized 3D animated feature film still, expressive warm bounce lighting, natural well-proportioned eyes and hands, "
            "cozy detailed interior, 35mm cinema lens, no text"
        ),
    ),
    ChannelPreset(
        id="cozy-chibi-anime",
        name="Cozy Chibi Anime",
        voice_label="Narradora",
        voice_id="es-ES-ElviraNeural",
        seconds_per_scene=4,
        has_character=True,
        category="Espiritualidad y Bienestar",
        character_hint="Cozy hand-painted chibi anime traveler in sage cardigan by a warm sunlit desk",
        preview_kind="cozy_anime",
        style_lock=(
            "cozy hand-painted anime illustration, warm golden hour desk lamp glow, pastel sage and terracotta palette, "
            "soft gouache background texture, clean balanced features, no text"
        ),
    ),
    ChannelPreset(
        id="manga-estudio-monocromo",
        name="Manga Estudio Monocromo",
        voice_label="Narrador",
        voice_id="es-MX-JorgeNeural",
        seconds_per_scene=4,
        has_character=False,
        category="Psicología y Misterio",
        preview_kind="manga_mono",
        style_lock=(
            "high-contrast monochrome Japanese manga panel art, dramatic speed lines and screentone shadows, "
            "sharp G-pen ink strokes, deep blacks, no text, no speech bubbles"
        ),
    ),
    ChannelPreset(
        id="cine-historico-1930",
        name="Cine Histórico 1930",
        voice_label="Narrador",
        voice_id="es-ES-AlvaroNeural",
        seconds_per_scene=5,
        has_character=False,
        category="Historia y Biografías",
        preview_kind="cinema_1930",
        style_lock=(
            "1930s archival 35mm silver-gelatin cinema still, tungsten key light, authentic vintage film grain, "
            "sepia-tinted shadows, period-accurate tailoring and props, no text"
        ),
    ),
    ChannelPreset(
        id="tinta-zen",
        name="Tinta Zen",
        voice_label="Narrador",
        voice_id="es-ES-AlvaroNeural",
        seconds_per_scene=5,
        has_character=False,
        category="Espiritualidad",
        preview_kind="zen_ink",
        style_lock=(
            "traditional sumi-e black ink wash painting on textured rice paper, subtle vermilion seal accent, "
            "generous negative space, tranquil atmospheric mist, no text"
        ),
    ),
    ChannelPreset(
        id="realista",
        name="Realista Documental",
        voice_label="Narrador",
        voice_id="es-ES-AlvaroNeural",
        seconds_per_scene=5,
        has_character=False,
        category="Documental",
        preview_kind="photoreal",
        style_lock=(
            "photorealistic documentary still, 35mm prime lens f/2.0, natural directional window light, "
            "true-to-life textures, subtle color grading, authentic facial proportions, no text, no watermarks"
        ),
    ),
)


# 10 nichos x 5 ideas listas (fiel a las capturas de ImperioProPreview)
NICHE_IDEAS_CATALOG: list[dict[str, Any]] = [
    {
        "id": "finanzas",
        "icon": "💰",
        "name": "Finanzas",
        "recommended_style": "codigo-c-infografia",
        "ideas": [
            {
                "title": "El interés compuesto explicado en 60 segundos",
                "teaser": "Por qué empezar con poco dinero diez años antes vale más que duplicar tu ahorro después...",
                "script": "El interés compuesto es la fuerza silenciosa que convierte pequeños aportes mensuales en patrimonio real. Cuando inviertes cien dólares al mes, al principio casi todo el crecimiento viene de tu bolsillo, pero después de unos años los rendimientos empiezan a generar sus propios rendimientos. Ahí ocurre el punto de inflexión: el tiempo pesa mucho más que la cantidad inicial.",
            },
            {
                "title": "La regla 50/30/20 en la vida real",
                "teaser": "Cómo organizar cualquier sueldo sin vivir contando cada centavo...",
                "script": "La mayoría abandona su presupuesto porque intenta anotar cada café que compra. La regla cincuenta, treinta, veinte simplifica todo en tres cubetas claras: la mitad de tus ingresos cubre necesidades esenciales, el treinta por ciento financia tu estilo de vida sin culpa, y el veinte por ciento construye tu libertad futura antes de gastar el resto.",
            },
            {
                "title": "Qué es la inflación y cómo te quita poder sin que lo notes",
                "teaser": "Un billete guardado bajo el colchón sigue siendo el mismo papel, pero compra cada vez menos...",
                "script": "Imagina que dejas mil dólares en un cajón durante diez años. Nadie entra a tu casa ni toca ese sobre, pero cuando vuelves a abrirlo solo alcanza para llenar la mitad del carrito del supermercado. Eso es la inflación: una fuga lenta de poder adquisitivo que castiga el dinero inmóvil.",
            },
            {
                "title": "El fondo de emergencia que te da paz mental",
                "teaser": "Cuánto dinero necesitas apartado para que un imprevisto no arruine tu año...",
                "script": "Un carro averiado o un gasto médico inesperado no debería empujarte a endeudarte al cuarenta por ciento anual. Un fondo de emergencia equivalente a entre tres y seis meses de tus gastos fijos básicos funciona como un cinturón de seguridad financiero: no busca volverte rico, sino impedir que tengas que malvender tus inversiones en el peor momento.",
            },
            {
                "title": "Cómo te cobra realmente la tarjeta de crédito",
                "teaser": "La trampa matemática del pago mínimo que puede duplicar tu deuda...",
                "script": "El pago mínimo está diseñado para que te sientas tranquilo hoy mientras pagas intereses durante años. Cada vez que cubres apenas esa fracción pequeña, casi todo tu dinero se va en intereses compuestos en tu contra, dejando el capital casi intacto mes tras mes.",
            },
        ],
    },
    {
        "id": "desarrollo-personal",
        "icon": "🧠",
        "name": "Desarrollo personal",
        "recommended_style": "infografia-amarilla-viral",
        "ideas": [
            {
                "title": "Cómo se forma un hábito que sí dura",
                "teaser": "Por qué la fuerza de voluntad falla a la tercera semana y cómo rediseñar tus señales...",
                "script": "Tu cerebro no repite acciones por motivación abstracta, sino por fricción y recompensa inmediata. Si dejas el libro sobre la almohada y escondes el control remoto en un cajón, reduces los pasos necesarios para empezar. Cuando un hábito toma menos de dos minutos al inicio, deja de requerir heroísmo diario.",
            },
            {
                "title": "Qué le pasa a tu cerebro al dormir profundo",
                "teaser": "Durante la noche tu mente ejecuta la limpieza química que decide tu claridad al día siguiente...",
                "script": "Mientras duermes profundo, el cerebro abre canales microscópicos para limpiar desechos metabólicos acumulados durante el día y consolida lo que aprendiste. Recortar dos horas de descanso nocturno no regala tiempo productivo: te cobra lucidez, memoria y paciencia durante toda la jornada.",
            },
            {
                "title": "La técnica Pomodoro sin volverte robot",
                "teaser": "Veinticinco minutos de foco real derrotan a cuatro horas mirando diez pestañas...",
                "script": "La multitarea divide tu atención en fragmentos caros de reconstruir. Al trabajar un solo bloque de veinticinco minutos con el teléfono fuera de vista y descansar cinco minutos reales sin pantallas, entrenas tu concentración como un músculo.",
            },
            {
                "title": "Aprender a decir no sin culpa",
                "teaser": "Cada compromiso pequeño que aceptas por compromiso roba espacio a lo que realmente importa...",
                "script": "Decir que sí a todo parece amabilidad, pero suele terminar en cansancio y promesas a medias. Un no claro, breve y respetuoso protege tu agenda y vuelve mucho más valioso cada sí que decides dar.",
            },
            {
                "title": "Veinte páginas al día cambian tu vocabulario y tu criterio",
                "teaser": "Un hábito silencioso de veinte minutos diarios equivale a más de quince libros al año...",
                "script": "No necesitas encerrarte un domingo entero para leer más. Veinte páginas antes de dormir toman quince minutos y suman más de siete mil páginas al año: suficientes para dominar cualquier tema nuevo desde cero.",
            },
        ],
    },
    {
        "id": "entretenimiento",
        "icon": "🎬",
        "name": "Entretenimiento",
        "recommended_style": "claymation-3d",
        "ideas": [
            {
                "title": "Ser presidente de EE. UU. por 1 día",
                "teaser": "De los códigos nucleares al menú de la Casa Blanca: minuto a minuto detrás del telón...",
                "script": "Tu reloj suena a las seis en punto y un asistente ya espera fuera de la habitación con la carpeta secreta de inteligencia nocturna. En cuestión de minutos descubres que el cargo más poderoso del planeta también es la agenda más vigilada del mundo.",
            },
            {
                "title": "Un día como capo histórico en los años 80",
                "teaser": "Paranoia constante, mensajes cifrados y el precio oculto de no confiar en nadie...",
                "script": "En las películas todo parece trajes elegantes y restaurantes privados, pero la realidad cotidiana estaba llena de teléfonos públicos, rutas cambiadas tres veces y la certeza de que cualquiera en la mesa podía estar grabando la conversación.",
            },
            {
                "title": "Un día viviendo como astronauta en órbita",
                "teaser": "Dieciséis amaneceres en veinticuatro horas y por qué hasta cepillarte los dientes es ingeniería...",
                "script": "Sin gravedad arriba ni abajo, cada gota de agua flota como una esfera perfecta. Los astronautas pasan dos horas diarias atados con arneses haciendo ejercicio para que sus huesos no olviden cómo sostener su propio peso al regresar a la Tierra.",
            },
            {
                "title": "El hombre que vendió la Torre Eiffel dos veces",
                "teaser": "La estafa más audaz de 1925 contada escena por escena...",
                "script": "En la primavera de 1925, Victor Lustig leyó una nota sobre el altísimo costo de reparar la Torre Eiffel. Días después convocó en secreto a los mayores chatarreros de París en un hotel de lujo haciéndose pasar por funcionario del ministerio.",
            },
            {
                "title": "El gato que fue elegido alcalde durante veinte años",
                "teaser": "La historia real de Talkeetna, un pueblo en Alaska cansado de los políticos tradicionales...",
                "script": "Cuando los habitantes de un pequeño pueblo turístico en Alaska consideraron que ningún candidato estaba a la altura, impulsaron una campaña de broma que terminó convirtiendo a un gato atigrado en el representante más querido del condado.",
            },
        ],
    },
    {
        "id": "salud",
        "icon": "🩺",
        "name": "Salud",
        "recommended_style": "pildora-cientifica-pastel",
        "ideas": [
            {
                "title": "Qué pasa en tu cuerpo cuando dejas el azúcar",
                "teaser": "Una lata de gaseosa puede tener casi diez cucharaditas de azúcar...",
                "script": "¿Qué pasa en tu cuerpo cuando dejas el azúcar? Una lata de gaseosa puede tener casi diez cucharaditas de azúcar. Ese azúcar entra rápido a tu sangre y luego llega el bajón. Por eso, a media tarde, bostezas y buscas otro dulce. Los primeros días pueden costar: cada vitrina de dulces te llama. Es normal: bebe agua y deja pasar el antojo. Poco a poco, llegas a la tarde con más energía. Tu paladar cambia y una fresa te sabe más dulce. Tu sonrisa lo agradece: las bacterias de las caries se alimentan de azúcar. Sin tantas calorías vacías, cuidar tu peso es más fácil. Ojo: la fruta no es el enemigo, trae fibra y vitaminas. Cambia la gaseosa por agua y el postre diario por fruta. Empieza hoy: tómate el café sin azúcar. Dejar el azúcar no le quita dulzura a tu vida: te devuelve el control.",
            },
            {
                "title": "Treinta minutos caminando cambian tu cuerpo",
                "teaser": "Qué pasa si caminas treinta minutos todos los días desde el primer minuto...",
                "script": "Desde el minuto cinco de una caminata a paso firme, tu corazón bombea con mayor eficiencia, tus músculos absorben glucosa sin depender de grandes picos de insulina y la tensión mental acumulada empieza a bajar de forma medible.",
            },
            {
                "title": "Qué le hace el estrés crónico a tu cuerpo",
                "teaser": "Suena el celular, es una mala noticia, y tu corazón dispara cortisol durante horas...",
                "script": "El sistema de alarma humano fue diseñado para escapar de un peligro breve, no para vivir encendido frente a correos electrónicos a medianoche. Cuando el cortisol permanece alto semana tras semana, tu digestión, tu sueño y tu memoria pagan la factura.",
            },
            {
                "title": "Qué pasa si duermes cinco horas cada noche",
                "teaser": "Tu cerebro empieza a fallar como un teléfono con poca batería...",
                "script": "Después de cinco días durmiendo solo cinco horas por noche, tus tiempos de reacción y tu control emocional se deterioran tanto como si hubieras pasado la noche en vela, aunque creas que ya te acostumbraste.",
            },
            {
                "title": "Cuánta agua necesitas de verdad al día",
                "teaser": "¿De verdad necesitas beber ocho vasos exactos sin contar alimentos ni clima?...",
                "script": "La famosa regla de los ocho vasos no distingue entre alguien que corre bajo el sol y alguien en oficina con aire acondicionado. Tu sed, el color claro de la orina y el agua presente en frutas y comidas cuentan la historia completa.",
            },
        ],
    },
    {
        "id": "motivacion",
        "icon": "🔥",
        "name": "Motivación",
        "recommended_style": "didactico-realismo-montana",
        "ideas": [
            {
                "title": "El primer paso es el más difícil por una razón física",
                "teaser": "La inercia mental antes de empezar cuesta el triple de energía que continuar...",
                "script": "Un cohete quema la mayor parte de su combustible en los primeros metros para despegar del suelo. Con cualquier proyecto difícil ocurre igual: la duda pesa más antes de empezar que a mitad del camino.",
            },
            {
                "title": "La disciplina siempre le gana a la motivación pasajera",
                "teaser": "Cómo avanzan quienes cumplen incluso los días sin ganas...",
                "script": "La motivación es una visita entusiasta que llega cuando todo va bien y desaparece los martes lluviosos. La disciplina es un sistema sencillo que ejecuta el mínimo acordado incluso cuando el ánimo está abajo.",
            },
            {
                "title": "Cómo entrena su mente un campeón bajo presión",
                "teaser": "El secreto invisible detrás de quienes no se congelan en el último minuto...",
                "script": "Los atletas de élite no esperan sentir calma antes de competir: ensayan el escenario más exigente cientos de veces hasta que su respiración y sus decisiones funcionan en piloto automático.",
            },
            {
                "title": "El fracaso es información, no una etiqueta",
                "teaser": "Por qué los intentos fallidos aceleran tu curva de aprendizaje si sabes leerlos...",
                "script": "Cada experimento que sale mal descarta una ruta errónea y señala dónde ajustar la próxima pieza. El error solo se vuelve derrota cuando dejas de mirar qué te estaba mostrando.",
            },
            {
                "title": "Mejora un uno por ciento cada día",
                "teaser": "Pequeños ajustes diarios acumulados se vuelven irreconocibles en doce meses...",
                "script": "Nadie transforma su vida en una madrugada heroica de año nuevo. Mejoras minúsculas repetidas durante trescientos días crean una ventaja silenciosa imposible de imitar de la noche a la mañana.",
            },
        ],
    },
    {
        "id": "historias-narradas",
        "icon": "📖",
        "name": "Historias narradas",
        "recommended_style": "3d-relajado-editorial",
        "ideas": [
            {
                "title": "La leyenda del pescador y la luna sobre el muelle",
                "teaser": "Un relato nocturno sobre la ambición, el silencio del mar y el valor de lo suficiente...",
                "script": "Cada amanecer, un viejo pescador lanzaba su red una sola vez antes de que saliera el sol. Decían en el puerto que podría hacerse rico con una flota entera, hasta que preguntó para qué querría descansar al final si ya descansaba cada tarde frente al mar.",
            },
            {
                "title": "El último tren de la estación vacía",
                "teaser": "Dos desconocidos comparten diez minutos bajo la lluvia y una decisión que aplazaron años...",
                "script": "El reloj de la estación marcaba las once cincuenta cuando las luces del andén parpadearon entre la niebla. En el banco de madera quedaba apenas una maleta gastada y un billete sin destino marcado.",
            },
            {
                "title": "El maestro que plantó un bosque en el desierto",
                "teaser": "Treinta años sembrando un árbol al día donde todos aseguraban que nada crecería...",
                "script": "Cuando empezó a cavar en la ladera seca, sus vecinos pensaron que había perdido la razón. Treinta años después, la sombra de miles de pinos había devuelto manantiales olvidados al valle entero.",
            },
            {
                "title": "El relojero ciego de Praga",
                "teaser": "Recordaba de memoria cada engranaje de la torre aunque había perdido la vista décadas atrás...",
                "script": "Con la punta de los dedos distinguía el desgaste de un diente de bronce mejor que cualquier aprendiz con lupa. Para él, el tiempo no se miraba en las agujas sino en el pulso exacto del péndulo.",
            },
            {
                "title": "La carta que llegó cuarenta años tarde",
                "teaser": "Hallada detrás de un buzón antiguo durante una reforma, cambió la vida de dos familias...",
                "script": "Cuando los albañiles retiraron el marco metálico de la oficina postal, cayó un sobre amarillento con estampilla de 1984. Su remitente nunca imaginó que la respuesta llegaría cuatro décadas después.",
            },
        ],
    },
    {
        "id": "espiritualidad",
        "icon": "🕊️",
        "name": "Espiritualidad",
        "recommended_style": "tinta-zen",
        "ideas": [
            {
                "title": "Un minuto para respirar y volver al centro",
                "teaser": "El puente más corto entre el ruido exterior y la calma interior...",
                "script": "Antes de responder con prisa, detente tres respiraciones largas. En esa breve pausa entre lo que ocurre afuera y lo que decides adentro habita toda tu serenidad.",
            },
            {
                "title": "El poder silencioso de agradecer cada mañana",
                "teaser": "Cómo entrenar tu mirada para notar lo que sí sostiene tu día...",
                "script": "La gratitud no ignora las dificultades reales, pero cambia el foco desde la carencia constante hacia la presencia viva de lo que ya camina contigo hoy.",
            },
            {
                "title": "Lo que enseña un río frente a las piedras",
                "teaser": "Fluir con constancia suaviza obstáculos que la fuerza bruta solo golpea...",
                "script": "El agua jamás discute con la roca que bloquea su paso: la rodea, la abraza y con paciencia termina moldeando su propio cauce hacia el océano.",
            },
            {
                "title": "Cinco minutos de silencio verdadero",
                "teaser": "Apagar las voces externas revela qué pensamientos estaban ocupando tu hogar mental...",
                "script": "Estamos tan rodeados de estímulos que cinco minutos sin ruido parecen eternos al principio, hasta que la mente decanta y vuelve la claridad natural.",
            },
            {
                "title": "Soltar lo que no puedes controlar",
                "teaser": "Dejar caer la mochila de piedras que cargabas pensando que protegía el camino...",
                "script": "Aferrarse al resultado perfecto solo multiplica la tensión presente. Cuando entregas lo que queda fuera de tus manos y cuidas con amor lo que sí depende de ti, caminas ligero.",
            },
        ],
    },
    {
        "id": "psicologia",
        "icon": "🧩",
        "name": "Psicología",
        "recommended_style": "webtoon-educativo-coreano",
        "ideas": [
            {
                "title": "El sesgo de confirmación explicado sin tecnicismos",
                "teaser": "Por qué dos personas ven los mismos hechos y salen más convencidas de ideas opuestas...",
                "script": "Tu cerebro actúa como un editor selectivo: recuerda vívidamente todo dato que confirma lo que ya creías y olvida rápido la evidencia incómoda que te obliga a cambiar de opinión.",
            },
            {
                "title": "El efecto Dunning-Kruger en la vida cotidiana",
                "teaser": "Por qué quien apenas empieza suele sentir más certeza que un experto...",
                "script": "Cuando conoces lo básico de un tema aún no ves la enorme profundidad de lo que ignoras. Solo cuando profundizas de verdad aparece la humildad del especialista.",
            },
            {
                "title": "La trampa de la dopamina rápida",
                "teaser": "Por qué deslizar videos cortos sin parar vuelve aburrida cualquier meta valiosa...",
                "script": "Cada estímulo instantáneo regala un pico barato de dopamina sin esfuerzo. Cuando acostumbras tu sistema nervioso a recompensas de tres segundos, leer o construir algo duradero parece lento.",
            },
            {
                "title": "El efecto espectador frente a una emergencia",
                "teaser": "Por qué una calle llena de gente a veces tarda más en ayudar que una sola persona...",
                "script": "Cuantos más testigos observan un problema al mismo tiempo, más se diluye la responsabilidad individual en la mente de cada uno pensando que alguien más ya intervino.",
            },
            {
                "title": "Por qué olvidamos casi todo lo que no evocamos",
                "teaser": "La curva del olvido y el truco sencillo para retener información semanas después...",
                "script": "El cerebro borra de inmediato aquello que percibe como pasivo. Explicar una idea en voz alta tras leerla duplica su permanencia en tu memoria.",
            },
        ],
    },
    {
        "id": "carros",
        "icon": "🚗",
        "name": "Carros",
        "recommended_style": "2d-stickman-taller",
        "ideas": [
            {
                "title": "Cómo funciona el motor de tu carro en cuatro tiempos",
                "teaser": "Admisión, compresión, explosión y escape ocurridos miles de veces por minuto...",
                "script": "Cada vez que pisas el acelerador, dentro de los cilindros ocurre una coreografía milimétrica de aire, combustible y chispa que convierte pequeñas explosiones controladas en movimiento suave hacia las ruedas.",
            },
            {
                "title": "Por qué los carros eléctricos aceleran tan rápido",
                "teaser": "Sin marchas que esperar: par instantáneo desde la primera milésima...",
                "script": "Un motor de combustión necesita subir revoluciones para entregar fuerza máxima. Un motor eléctrico aplica campo magnético directo al instante, empujando desde cero revoluciones sin retardos.",
            },
            {
                "title": "Qué hace realmente el sistema ABS cuando frenas fuerte",
                "teaser": "Por qué el pedal vibra y salva tu dirección sobre pavimento mojado...",
                "script": "Si las llantas se bloquean por completo, el carro patina recto aunque gires el volante. El ABS libera y vuelve a morder el disco decenas de veces por segundo para conservar el agarre.",
            },
            {
                "title": "Por qué tu carro pierde tanto valor al salir de la agencia",
                "teaser": "La curva oculta de depreciación y cuándo conviene comprar usado...",
                "script": "En los primeros tres años, un vehículo nuevo sufre su caída porcentual más pronunciada mientras conserva prácticamente intacta su vida útil mecánica.",
            },
            {
                "title": "Por qué los carros modernos se arrugan en un choque",
                "teaser": "No es porque sean más frágiles: están diseñados para absorber energía lejos de ti...",
                "script": "Un chasis rígido de acero antiguo parecía intacto tras un impacto, pero transmitía toda esa sacudida brutal directo a los ocupantes. Las zonas deformables programadas sacrifican chapa para salvar vidas.",
            },
        ],
    },
    {
        "id": "viajes",
        "icon": "✈️",
        "name": "Viajes",
        "recommended_style": "realismo-cinematografico-nocturno",
        "ideas": [
            {
                "title": "Qué es el jet lag y cómo vencerlo en el primer día",
                "teaser": "Tu reloj biológico funciona con luz solar, no con el reloj del aeropuerto...",
                "script": "Cruzar seis husos horarios descoordina tu reloj interno con el sol local. Exponerte a luz natural en el momento correcto de destino reajusta tu ritmo circadiano en la mitad de tiempo.",
            },
            {
                "title": "Cómo viajar con poco dinero sin sacrificar experiencias",
                "teaser": "Estrategias reales de temporada media, escalas inteligentes y comida local...",
                "script": "La mayoría gasta el doble por reservar en las mismas dos semanas pico que todos. Mover tus fechas diez días y elegir barrios locales auténticos transforma el presupuesto completo.",
            },
            {
                "title": "Cómo funcionan los trenes bala de Japón",
                "teaser": "Puntualidad medida en segundos y vías independientes sin pasos a nivel...",
                "script": "El Shinkansen mantiene su récord legendario de puntualidad combinando vías dedicadas, aerodinámica inspirada en aves y revisión nocturna diaria tras el último servicio.",
            },
            {
                "title": "El Camino de Santiago: qué cambia después de caminar cientos de kilómetros",
                "teaser": "Una mochila de siete kilos basta para descubrir cuánto equipaje sobra en la vida...",
                "script": "A partir del quinto día caminando entre aldeas antiguas, el ruido cotidiano se apaga y entiendes que tus pies solo necesitan agua, sombra y la siguiente flecha amarilla.",
            },
            {
                "title": "Islandia, tierra de hielo y fuego explicada",
                "teaser": "Glaciares milenarios conviviendo sobre energía geotérmica viva...",
                "script": "Pocas islas reúnen campos de lava humeante, cascadas gigantes y playas de arena negra a pocos minutos de distancia bajo cielos árticos cambiantes.",
            },
        ],
    },
]


# Catálogo de voces multilingües para el selector del Paso 1
VOICE_CATALOG: list[dict[str, Any]] = [
    {"id": "es-ES-AlvaroNeural", "name": "Narrador — Álvaro", "gender": "Hombre", "lang": "Español", "provider": "edge", "free": True, "featured": True, "desc": "Claro, equilibrado y documental"},
    {"id": "es-MX-DaliaNeural", "name": "Mia — Dalia Warm Spanish", "gender": "Mujer", "lang": "Español", "provider": "edge", "free": True, "featured": True, "desc": "Cálida, cercana y natural"},
    {"id": "es-MX-JorgeNeural", "name": "Víctor López — Jorge Podcast", "gender": "Hombre", "lang": "Español", "provider": "edge", "free": True, "featured": True, "desc": "Grave, enérgico para YouTube"},
    {"id": "es-CO-GonzaloNeural", "name": "Miguel Paz — Gonzalo", "gender": "Hombre", "lang": "Español", "provider": "edge", "free": True, "featured": True, "desc": "Autoritativo e inmersivo"},
    {"id": "es-ES-ElviraNeural", "name": "Elvira — Informativa", "gender": "Mujer", "lang": "Español", "provider": "edge", "free": True, "featured": True, "desc": "Profesional, ideal salud y ciencia"},
    {"id": "es-CO-SalomeNeural", "name": "Salomé — Storytelling", "gender": "Mujer", "lang": "Español", "provider": "edge", "free": True, "featured": False, "desc": "Suave y expresiva"},
    {"id": "es-AR-TomasNeural", "name": "Tomás — Cono Sur", "gender": "Hombre", "lang": "Español", "provider": "edge", "free": True, "featured": False, "desc": "Dinámico y narrativo"},
    {"id": "es-AR-ElenaNeural", "name": "Elena — Reflexiva", "gender": "Mujer", "lang": "Español", "provider": "edge", "free": True, "featured": False, "desc": "Pausada para historias"},
    {"id": "es-CL-LorenzoNeural", "name": "Lorenzo — Documental", "gender": "Hombre", "lang": "Español", "provider": "edge", "free": True, "featured": False, "desc": "Firme y didáctico"},
    {"id": "es-CL-CatalinaNeural", "name": "Catalina — Explicativa", "gender": "Mujer", "lang": "Español", "provider": "edge", "free": True, "featured": False, "desc": "Clara para tutoriales"},
    {"id": "en-US-AndrewNeural", "name": "David — Andrew Documentary", "gender": "Hombre", "lang": "English", "provider": "edge", "free": True, "featured": True, "desc": "Warm & confident YouTube narrator"},
    {"id": "en-US-AvaNeural", "name": "Ava — Crisp Explainer", "gender": "Mujer", "lang": "English", "provider": "edge", "free": True, "featured": True, "desc": "Expressive modern creator tone"},
    {"id": "pt-BR-AntonioNeural", "name": "Antônio — Português", "gender": "Hombre", "lang": "Português", "provider": "edge", "free": True, "featured": False, "desc": "Grave e claro para canais"},
    {"id": "elevenlabs:JBFqnCBsd6RMkjVDRZzb", "name": "George Pro (ElevenLabs)", "gender": "Hombre", "lang": "Multilingüe", "provider": "elevenlabs", "free": False, "featured": True, "desc": "Estudio cinematográfico con Auto-QA"},
    {"id": "dubvoice:1195", "name": "DubVoice Español Pro", "gender": "Hombre", "lang": "Español", "provider": "dubvoice", "free": False, "featured": True, "desc": "Voz humana natural vía DubVoice"},
    {"id": "dubvoice:1196", "name": "DubVoice Narradora Cálida", "gender": "Mujer", "lang": "Español", "provider": "dubvoice", "free": False, "featured": False, "desc": "Expresiva en español vía DubVoice"},
    {"id": "openai:onyx", "name": "Onyx HD (OpenAI TTS)", "gender": "Hombre", "lang": "Multilingüe", "provider": "openai", "free": False, "featured": False, "desc": "Grave y limpio para documentales"},
    {"id": "openai:nova", "name": "Nova HD (OpenAI TTS)", "gender": "Mujer", "lang": "Multilingüe", "provider": "openai", "free": False, "featured": False, "desc": "Natural y expresiva"},
]


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug or "canal-personalizado"


def render_style_preview_svg(preset: ChannelPreset) -> str:
    """Genera una ilustración SVG limpia (640x360) representativa de cada estilo visual."""
    kind = (preset.preview_kind or "").strip().lower()
    if not kind:
        slug = preset.id.lower()
        if "pildora" in slug:
            kind = "pill_lab"
        elif "codigo-c" in slug:
            kind = "clean_infographic"
        elif "amarilla" in slug:
            kind = "yellow_brain"
        elif "stickman" in slug:
            kind = "stickman_workshop"
        elif "mascota" in slug:
            kind = "mascot_jar"
        elif "explainer" in slug:
            kind = "warm_explainer"
        elif "medico" in slug:
            kind = "medical_pastel"
        elif "basico" in slug:
            kind = "basic_2d"
        elif "montana" in slug or "naturaleza" in slug:
            kind = "mountain_dawn"
        elif "relajado" in slug:
            kind = "warm_lamp_reader"
        elif "clay" in slug:
            kind = "claymation"
        elif "fieltro" in slug:
            kind = "felt_kawaii"
        elif "vintage" in slug:
            kind = "vintage_collage"
        elif "webtoon" in slug:
            kind = "webtoon"
        elif "anatom" in slug:
            kind = "anatomy_clean"
        elif "nerum" in slug or "lujo" in slug:
            kind = "luxury_gold"
        elif "nocturno" in slug:
            kind = "noir_night"
        elif "financiero" in slug:
            kind = "finance_vector"
        elif "pixar" in slug:
            kind = "pixar_3d"
        elif "chibi" in slug or "anime" in slug:
            kind = "cozy_anime"
        elif "manga" in slug:
            kind = "manga_mono"
        elif "1930" in slug:
            kind = "cinema_1930"
        elif "zen" in slug:
            kind = "zen_ink"
        else:
            kind = "photoreal"

    title_safe = _html_escape(preset.name[:32])

    scenes: dict[str, str] = {
        "pill_lab": """
<rect width="640" height="360" fill="#eef4f6"/>
<rect x="0" y="250" width="640" height="110" fill="#dce6ea"/>
<rect x="36" y="42" width="130" height="96" rx="10" fill="#ffffff" stroke="#c3d4dc" stroke-width="3"/>
<path d="M56 105 C76 70, 108 118, 146 66" fill="none" stroke="#e11d48" stroke-width="6" stroke-linecap="round"/>
<rect x="200" y="58" width="120" height="220" rx="58" fill="#be123c" stroke="#1e293b" stroke-width="5"/>
<rect x="178" y="160" width="164" height="125" rx="18" fill="#ffffff" stroke="#1e293b" stroke-width="5"/>
<path d="M260 160 L260 285 M226 162 L260 205 L294 162" stroke="#94a3b8" stroke-width="4" fill="none"/>
<circle cx="240" cy="112" r="8" fill="#1e293b"/><circle cx="282" cy="112" r="8" fill="#1e293b"/>
<path d="M244 132 Q261 142 278 132" stroke="#1e293b" stroke-width="4" fill="none" stroke-linecap="round"/>
<rect x="380" y="110" width="84" height="142" rx="14" fill="#dc2626" stroke="#1e293b" stroke-width="5"/>
<ellipse cx="422" cy="114" rx="40" ry="10" fill="#cbd5e1" stroke="#1e293b" stroke-width="4"/>
<path d="M384 168 Q422 186 460 168" stroke="#ffffff" stroke-width="8" fill="none"/>
<path d="M495 250 L515 165 L545 165 L565 250 Z" fill="#99f6e4" opacity="0.7" stroke="#0f766e" stroke-width="4"/>
<circle cx="530" cy="145" r="7" fill="#14b8a6"/><circle cx="542" cy="128" r="5" fill="#14b8a6"/>
""",
        "clean_infographic": """
<defs><linearGradient id="bgci" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#f8fafc"/><stop offset="1" stop-color="#e2e8f0"/></linearGradient></defs>
<rect width="640" height="360" fill="url(#bgci)"/>
<rect x="0" y="258" width="640" height="102" fill="#cbd5e1"/>
<g transform="translate(80,145)">
  <rect x="0" y="42" width="120" height="58" rx="16" fill="#0f172a"/><rect x="18" y="16" width="82" height="32" rx="12" fill="#1e293b"/>
  <circle cx="30" cy="102" r="18" fill="#020617"/><circle cx="30" cy="102" r="8" fill="#94a3b8"/>
  <circle cx="92" cy="102" r="18" fill="#020617"/><circle cx="92" cy="102" r="8" fill="#94a3b8"/>
</g>
<g transform="translate(260,138)">
  <rect x="0" y="46" width="124" height="60" rx="16" fill="#0284c7"/><rect x="20" y="16" width="84" height="36" rx="12" fill="#38bdf8"/>
  <circle cx="30" cy="108" r="19" fill="#0f172a"/><circle cx="30" cy="108" r="8" fill="#e2e8f0"/>
  <circle cx="94" cy="108" r="19" fill="#0f172a"/><circle cx="94" cy="108" r="8" fill="#e2e8f0"/>
</g>
<g transform="translate(442,145)">
  <rect x="0" y="42" width="120" height="58" rx="16" fill="#334155"/><rect x="18" y="16" width="82" height="32" rx="12" fill="#64748b"/>
  <circle cx="30" cy="102" r="18" fill="#020617"/><circle cx="30" cy="102" r="8" fill="#cbd5e1"/>
  <circle cx="92" cy="102" r="18" fill="#020617"/><circle cx="92" cy="102" r="8" fill="#cbd5e1"/>
</g>
<rect x="92" y="48" width="110" height="44" rx="10" fill="#ffffff" stroke="#cbd5e1" stroke-width="2"/>
<rect x="265" y="48" width="110" height="44" rx="10" fill="#e0f2fe" stroke="#38bdf8" stroke-width="3"/>
<rect x="440" y="48" width="110" height="44" rx="10" fill="#ffffff" stroke="#cbd5e1" stroke-width="2"/>
""",
        "yellow_brain": """
<rect width="640" height="360" fill="#facc15"/>
<rect x="42" y="255" width="556" height="80" rx="16" fill="#ca8a04" opacity="0.25"/>
<circle cx="245" cy="182" r="78" fill="#f9a8d4" stroke="#18181b" stroke-width="6"/>
<path d="M188 158 Q210 130 245 140 Q280 130 302 158" fill="none" stroke="#18181b" stroke-width="5"/>
<circle cx="222" cy="176" r="8" fill="#18181b"/><circle cx="268" cy="176" r="8" fill="#18181b"/>
<path d="M232 204 Q245 216 258 204" fill="none" stroke="#18181b" stroke-width="5" stroke-linecap="round"/>
<rect x="372" y="70" width="206" height="122" rx="22" fill="#ffffff" stroke="#18181b" stroke-width="5"/>
<circle cx="430" cy="130" r="26" fill="#38bdf8"/><path d="M418 130 L428 140 L444 120" stroke="#ffffff" stroke-width="6" fill="none" stroke-linecap="round"/>
<rect x="472" y="114" width="82" height="12" rx="6" fill="#18181b"/><rect x="472" y="138" width="60" height="10" rx="5" fill="#94a3b8"/>
""",
        "stickman_workshop": """
<rect width="640" height="360" fill="#3f3f46"/>
<rect x="0" y="240" width="640" height="120" fill="#27272a"/>
<rect x="36" y="40" width="210" height="150" rx="8" fill="#1e293b" stroke="#52525b" stroke-width="4"/>
<rect x="400" y="140" width="200" height="110" rx="12" fill="#991b1b" stroke="#18181b" stroke-width="4"/>
<circle cx="240" cy="112" r="36" fill="#ffffff" stroke="#18181b" stroke-width="5"/>
<circle cx="228" cy="108" r="5" fill="#18181b"/><circle cx="252" cy="108" r="5" fill="#18181b"/>
<rect x="214" y="152" width="52" height="92" rx="14" fill="#2563eb" stroke="#18181b" stroke-width="5"/>
<path d="M214 166 L158 205 M266 166 L325 192" stroke="#18181b" stroke-width="7" stroke-linecap="round"/>
<circle cx="332" cy="192" r="14" fill="#f59e0b" stroke="#18181b" stroke-width="4"/>
""",
        "mascot_jar": """
<rect width="640" height="360" fill="#f1f5f9"/>
<rect x="0" y="268" width="640" height="92" fill="#e2e8f0"/>
<circle cx="195" cy="126" r="38" fill="#ffffff" stroke="#0f172a" stroke-width="5"/>
<circle cx="184" cy="122" r="5" fill="#0f172a"/><circle cx="206" cy="122" r="5" fill="#0f172a"/>
<rect x="160" y="166" width="70" height="86" rx="18" fill="#1d4ed8" stroke="#0f172a" stroke-width="5"/>
<path d="M230 185 L292 175" stroke="#0f172a" stroke-width="6" stroke-linecap="round"/>
<rect x="355" y="90" width="160" height="176" rx="22" fill="#ffffff" fill-opacity="0.7" stroke="#64748b" stroke-width="5"/>
<rect x="380" y="68" width="110" height="24" rx="8" fill="#94a3b8"/>
<g fill="#ef4444" stroke="#991b1b" stroke-width="2">
  <rect x="380" y="220" width="32" height="32" rx="4"/><rect x="418" y="220" width="32" height="32" rx="4"/><rect x="456" y="220" width="32" height="32" rx="4"/>
  <rect x="396" y="182" width="32" height="32" rx="4"/><rect x="436" y="182" width="32" height="32" rx="4"/>
  <rect x="416" y="144" width="32" height="32" rx="4"/>
</g>
""",
        "warm_explainer": """
<defs><linearGradient id="bgwe" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#fef3c7"/><stop offset="1" stop-color="#fde68a"/></linearGradient></defs>
<rect width="640" height="360" fill="url(#bgwe)"/>
<rect x="0" y="250" width="640" height="110" fill="#d97706" opacity="0.22"/>
<circle cx="320" cy="96" r="46" fill="#d97706"/><path d="M250 248 C255 162, 385 162, 390 248 Z" fill="#0f766e"/>
<circle cx="305" cy="92" r="5" fill="#451a03"/><circle cx="335" cy="92" r="5" fill="#451a03"/>
<rect x="260" y="218" width="120" height="96" rx="10" fill="#ffffff" fill-opacity="0.82" stroke="#78350f" stroke-width="4"/>
<rect x="282" y="266" width="24" height="24" fill="#f8fafc" stroke="#cbd5e1" stroke-width="2"/>
<rect x="312" y="266" width="24" height="24" fill="#f8fafc" stroke="#cbd5e1" stroke-width="2"/>
<rect x="342" y="266" width="24" height="24" fill="#f8fafc" stroke="#cbd5e1" stroke-width="2"/>
<rect x="132" y="112" width="110" height="94" rx="18" fill="#ffffff" stroke="#b45309" stroke-width="3"/>
<circle cx="187" cy="159" r="24" fill="#f59e0b" opacity="0.35"/>
""",
        "medical_pastel": """
<rect width="640" height="360" fill="#f8fafc"/>
<circle cx="120" cy="110" r="64" fill="#fce7f3"/><circle cx="520" cy="115" r="56" fill="#dcfce7"/>
<rect x="210" y="80" width="150" height="245" rx="34" fill="#ffffff" stroke="#cbd5e1" stroke-width="5"/>
<circle cx="285" cy="110" r="46" fill="#cbd5e1"/>
<circle cx="270" cy="108" r="6" fill="#334155"/><circle cx="300" cy="108" r="6" fill="#334155"/>
<path d="M248 164 Q285 210 322 164" fill="none" stroke="#64748b" stroke-width="6" stroke-linecap="round"/>
<rect x="415" y="128" width="102" height="148" rx="20" fill="#bae6fd" stroke="#0284c7" stroke-width="4"/>
<circle cx="466" cy="200" r="28" fill="#38bdf8" opacity="0.5"/>
""",
        "basic_2d": """
<rect width="640" height="360" fill="#e5e7eb"/>
<rect x="0" y="268" width="640" height="92" fill="#d1d5db"/>
<rect x="278" y="64" width="278" height="170" rx="12" fill="#ffffff" stroke="#9ca3af" stroke-width="4"/>
<circle cx="378" cy="148" r="52" fill="#3b82f6" opacity="0.82"/>
<path d="M378 148 L418 116 A52 52 0 0 1 428 160 Z" fill="#f59e0b"/>
<rect x="454" y="112" width="74" height="14" rx="7" fill="#60a5fa"/><rect x="454" y="140" width="58" height="14" rx="7" fill="#93c5fd"/>
<circle cx="152" cy="130" r="36" fill="#ffffff" stroke="#374151" stroke-width="5"/>
<rect x="122" y="170" width="60" height="98" rx="14" fill="#ef4444" stroke="#374151" stroke-width="5"/>
""",
        "mountain_dawn": """
<defs><linearGradient id="sky_md" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#0f172a"/><stop offset="1" stop-color="#1e3a5f"/></linearGradient></defs>
<rect width="640" height="360" fill="url(#sky_md)"/>
<polygon points="0,360 190,115 410,360" fill="#1e293b"/>
<polygon points="180,360 440,85 640,360" fill="#0f172a"/>
<polygon points="240,360 325,180 430,360" fill="#334155"/>
<circle cx="322" cy="160" r="14" fill="#dc2626"/>
<rect x="312" y="174" width="20" height="34" rx="5" fill="#dc2626"/>
<path d="M322 140 L322 70" stroke="#38bdf8" stroke-width="3" stroke-dasharray="6,6" opacity="0.5"/>
""",
        "warm_lamp_reader": """
<defs><radialGradient id="lamp_g" cx="52%" cy="54%" r="55%"><stop offset="0" stop-color="#fbbf24" stop-opacity="0.7"/><stop offset="1" stop-color="#1c1917" stop-opacity="0.98"/></radialGradient></defs>
<rect width="640" height="360" fill="#1c1917"/>
<rect x="28" y="30" width="140" height="300" fill="#292524"/><rect x="472" y="30" width="140" height="300" fill="#292524"/>
<rect width="640" height="360" fill="url(#lamp_g)"/>
<circle cx="320" cy="148" r="54" fill="#f59e0b" opacity="0.85"/>
<path d="M240 310 C252 215, 388 215, 400 310 Z" fill="#78350f"/>
<rect x="255" y="232" width="130" height="68" rx="8" fill="#fef3c7" stroke="#92400e" stroke-width="4"/>
""",
        "claymation": """
<rect width="640" height="360" fill="#292524"/>
<rect x="24" y="28" width="190" height="190" rx="14" fill="#1d4ed8"/><rect x="34" y="38" width="170" height="170" rx="10" fill="#3b82f6"/>
<rect x="390" y="55" width="150" height="120" rx="12" fill="#38bdf8" stroke="#78350f" stroke-width="10"/>
<rect x="0" y="242" width="640" height="118" fill="#78350f"/>
<circle cx="290" cy="145" r="46" fill="#e7a675"/><path d="M246 135 C255 95, 325 95, 334 135 Z" fill="#292524"/>
<rect x="242" y="192" width="96" height="90" rx="28" fill="#0f766e"/>
<ellipse cx="442" cy="240" rx="34" ry="18" fill="#cbd5e1"/>
""",
        "felt_kawaii": """
<rect width="640" height="360" fill="#27201a"/>
<rect x="0" y="236" width="640" height="124" fill="#443326"/>
<ellipse cx="320" cy="196" rx="120" ry="118" fill="#f5e6d3"/>
<ellipse cx="220" cy="112" rx="34" ry="44" fill="#e8d4bc"/><ellipse cx="420" cy="112" rx="34" ry="44" fill="#e8d4bc"/>
<circle cx="282" cy="164" r="10" fill="#1c1917"/><circle cx="358" cy="164" r="10" fill="#1c1917"/>
<ellipse cx="320" cy="186" rx="14" ry="9" fill="#443326"/>
<rect x="292" y="220" width="56" height="72" rx="10" fill="#dc2626"/>
""",
        "vintage_collage": """
<rect width="640" height="360" fill="#450a0a"/>
<circle cx="195" cy="215" r="92" fill="#9a3412"/><ellipse cx="195" cy="135" rx="82" ry="22" fill="#c2410c"/>
<circle cx="435" cy="148" r="56" fill="#d4d4d8"/><path d="M352 330 C362 225, 508 225, 518 330 Z" fill="#f4f4f5"/>
<rect x="385" y="70" width="100" height="44" rx="22" fill="#a1a1aa"/>
<circle cx="418" cy="148" r="7" fill="#18181b"/><circle cx="452" cy="148" r="7" fill="#18181b"/>
""",
        "webtoon": """
<defs><linearGradient id="bgwt" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#0f172a"/><stop offset="1" stop-color="#312e81"/></linearGradient></defs>
<rect width="640" height="360" fill="url(#bgwt)"/>
<circle cx="230" cy="122" r="46" fill="#fde2cc"/><path d="M180 120 C192 68, 272 68, 280 122 L286 172 L176 172 Z" fill="#1e293b"/>
<path d="M168 310 C180 202, 280 202, 292 310 Z" fill="#93c5fd"/>
<rect x="358" y="135" width="76" height="122" rx="14" fill="#ef4444" stroke="#fca5a5" stroke-width="4"/>
<rect x="470" y="95" width="112" height="120" rx="12" fill="#0ea5e9" fill-opacity="0.22" stroke="#38bdf8" stroke-width="3"/>
""",
        "anatomy_clean": """
<rect width="640" height="360" fill="#ffffff"/>
<rect x="108" y="65" width="150" height="225" rx="34" fill="#e2e8f0" stroke="#475569" stroke-width="4"/>
<circle cx="183" cy="175" r="46" fill="#f8fafc" stroke="#64748b" stroke-width="3" stroke-dasharray="6,5"/>
<rect x="160" y="152" width="46" height="46" rx="8" fill="#38bdf8" opacity="0.5"/>
<rect x="345" y="102" width="215" height="135" rx="14" fill="#f8fafc" stroke="#64748b" stroke-width="4"/>
<path d="M270 175 L334 175" stroke="#0284c7" stroke-width="5" marker-end="url(#arr)"/>
<rect x="374" y="138" width="44" height="44" rx="6" fill="#0284c7" opacity="0.75"/>
<rect x="434" y="138" width="44" height="44" rx="6" fill="#38bdf8" opacity="0.75"/>
""",
        "noir_night": """
<defs><linearGradient id="nnbg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#050b14"/><stop offset="1" stop-color="#0c1f30"/></linearGradient></defs>
<rect width="640" height="360" fill="url(#nnbg)"/>
<rect x="45" y="55" width="120" height="230" fill="#0f172a"/><rect x="195" y="30" width="160" height="255" fill="#1e293b"/>
<rect x="385" y="75" width="180" height="210" fill="#0f172a"/>
<circle cx="155" cy="145" r="65" fill="#06b6d4" opacity="0.22"/><circle cx="480" cy="175" r="78" fill="#f59e0b" opacity="0.22"/>
<rect x="0" y="280" width="640" height="80" fill="#020617"/>
<ellipse cx="155" cy="312" rx="90" ry="8" fill="#22d3ee" opacity="0.45"/><ellipse cx="480" cy="318" rx="110" ry="9" fill="#fbbf24" opacity="0.4"/>
""",
        "luxury_gold": """
<defs><linearGradient id="lgbg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#09090b"/><stop offset="1" stop-color="#1c1917"/></linearGradient></defs>
<rect width="640" height="360" fill="url(#lgbg)"/>
<rect x="115" y="55" width="410" height="250" rx="14" fill="none" stroke="#d4af37" stroke-width="3" opacity="0.65"/>
<circle cx="320" cy="180" r="82" fill="#d4af37" opacity="0.18"/>
<polygon points="320,92 396,180 320,268 244,180" fill="none" stroke="#fcd34d" stroke-width="4"/>
<circle cx="320" cy="180" r="22" fill="#fbbf24"/>
""",
        "finance_vector": """
<rect width="640" height="360" fill="#0f292e"/>
<rect x="0" y="264" width="640" height="96" fill="#0b1f23"/>
<rect x="92" y="182" width="58" height="82" rx="6" fill="#14b8a6"/><rect x="172" y="142" width="58" height="122" rx="6" fill="#2dd4bf"/>
<rect x="252" y="96" width="58" height="168" rx="6" fill="#fbbf24"/>
<path d="M98 165 L195 112 L285 68 L360 95 L495 45" fill="none" stroke="#fef3c7" stroke-width="7" stroke-linecap="round"/>
<rect x="395" y="110" width="165" height="154" rx="12" fill="#134e4a" stroke="#5eead4" stroke-width="4"/>
""",
        "pixar_3d": """
<defs><radialGradient id="p3d" cx="50%" cy="45%" r="60%"><stop offset="0" stop-color="#f59e0b" stop-opacity="0.45"/><stop offset="1" stop-color="#1e1b4b"/></radialGradient></defs>
<rect width="640" height="360" fill="url(#p3d)"/>
<circle cx="290" cy="150" r="56" fill="#fed7aa"/><path d="M235 140 C248 84, 338 84, 346 142 Z" fill="#7c2d12"/>
<path d="M210 315 C224 218, 356 218, 370 315 Z" fill="#ea580c"/>
<circle cx="272" cy="148" r="7" fill="#1e293b"/><circle cx="308" cy="148" r="7" fill="#1e293b"/>
<rect x="430" y="175" width="90" height="90" rx="18" fill="#fbbf24" opacity="0.8"/>
""",
        "cozy_anime": """
<rect width="640" height="360" fill="#2d3a30"/>
<rect x="42" y="42" width="190" height="150" rx="12" fill="#fef3c7" opacity="0.9"/>
<circle cx="350" cy="156" r="46" fill="#fde68a"/><path d="M300 150 C310 96, 392 96, 400 150 Z" fill="#451a03"/>
<path d="M276 300 C290 212, 410 212, 424 300 Z" fill="#6b8f71"/>
<rect x="0" y="274" width="640" height="86" fill="#422006"/>
""",
        "manga_mono": """
<rect width="640" height="360" fill="#18181b"/>
<polygon points="40,40 300,40 260,320 40,320" fill="#f4f4f5"/>
<polygon points="325,40 600,40 600,190 295,190" fill="#e4e4e7"/>
<polygon points="292,210 600,210 600,320 278,320" fill="#d4d4d8"/>
<path d="M55 75 L250 180 M55 150 L240 240 M340 65 L580 165" stroke="#18181b" stroke-width="5"/>
""",
        "cinema_1930": """
<rect width="640" height="360" fill="#272017"/>
<circle cx="320" cy="150" r="95" fill="#786346" opacity="0.35"/>
<rect x="130" y="80" width="380" height="200" rx="10" fill="none" stroke="#d6c29f" stroke-width="4" opacity="0.6"/>
<circle cx="320" cy="175" r="48" fill="#d6c29f"/><path d="M245 310 C258 228, 382 228, 395 310 Z" fill="#a89474"/>
""",
        "zen_ink": """
<rect width="640" height="360" fill="#f5efe6"/>
<path d="M0 280 Q150 120 310 250 T640 210 L640 360 L0 360 Z" fill="#3f3f46" opacity="0.82"/>
<path d="M0 310 Q240 190 480 285 T640 260 L640 360 L0 360 Z" fill="#18181b" opacity="0.9"/>
<circle cx="490" cy="96" r="34" fill="#dc2626" opacity="0.85"/>
""",
        "photoreal": """
<defs><linearGradient id="prbg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#0f172a"/><stop offset="1" stop-color="#1e293b"/></linearGradient></defs>
<rect width="640" height="360" fill="url(#prbg)"/>
<circle cx="230" cy="160" r="88" fill="#38bdf8" opacity="0.22"/><circle cx="430" cy="185" r="96" fill="#f97316" opacity="0.24"/>
<rect x="120" y="68" width="400" height="224" rx="18" fill="none" stroke="#94a3b8" stroke-width="3" opacity="0.45"/>
<circle cx="320" cy="180" r="44" fill="none" stroke="#f8fafc" stroke-width="4" opacity="0.7"/>
""",
    }

    body = scenes.get(kind, scenes["photoreal"])
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 360" width="640" height="360">'
        f"{body}"
        '<rect x="0" y="308" width="640" height="52" fill="#09090b" fill-opacity="0.72"/>'
        f'<text x="20" y="340" font-family="system-ui,Segoe UI,sans-serif" font-size="18" font-weight="700" fill="#fafafa">{title_safe}</text>'
        "</svg>"
    )
    return svg


class ChannelStore:
    """Almacena los estilos base más los canales creados por el usuario."""

    def __init__(self, store_path: Path) -> None:
        self.store_path = store_path
        self.store_path.parent.mkdir(parents=True, exist_ok=True)

    def _load_custom(self) -> list[ChannelPreset]:
        if not self.store_path.exists():
            return []
        raw = json.loads(self.store_path.read_text(encoding="utf-8"))
        out: list[ChannelPreset] = []
        for item in raw:
            valid_fields = {k: v for k, v in item.items() if k in ChannelPreset.__dataclass_fields__}
            out.append(ChannelPreset(**valid_fields))
        return out

    def _save_custom(self, customs: list[ChannelPreset]) -> None:
        self.store_path.write_text(
            json.dumps([asdict(c) for c in customs], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def list_channels(self) -> list[dict[str, Any]]:
        hidden_file = self.store_path.with_name("hidden_channels.json")
        hidden = set(json.loads(hidden_file.read_text(encoding="utf-8"))) if hidden_file.exists() else set()
        items = [c.to_dict() for c in DEFAULT_CHANNELS if c.id not in hidden]
        items.extend(c.to_dict() for c in self._load_custom())
        return items

    def get_channel(self, channel_id: str) -> ChannelPreset:
        for c in DEFAULT_CHANNELS:
            if c.id == channel_id:
                return c
        for c in self._load_custom():
            if c.id == channel_id:
                return c
        return DEFAULT_CHANNELS[0]

    def create_channel(
        self,
        name: str,
        style_lock: str,
        voice_id: str = "es-ES-AlvaroNeural",
        voice_label: str = "Narrador",
        seconds_per_scene: int = 5,
        has_character: bool = False,
        character_hint: str = "",
    ) -> dict[str, Any]:
        customs = self._load_custom()
        cid = _slugify(name)
        existing_ids = {c["id"] for c in self.list_channels()}
        if cid in existing_ids:
            cid = f"{cid}-{len(customs) + 1}"
        preset = ChannelPreset(
            id=cid,
            name=name.strip(),
            voice_label=voice_label.strip() or "Narrador",
            voice_id=voice_id.strip() or "es-ES-AlvaroNeural",
            seconds_per_scene=max(3, min(15, int(seconds_per_scene))),
            style_lock=style_lock.strip(),
            is_custom=True,
            has_character=bool(has_character or bool(character_hint.strip())),
            category="Personalizado",
            character_hint=character_hint.strip(),
            preview_kind="photoreal",
        )
        customs.append(preset)
        self._save_custom(customs)
        return preset.to_dict()

    def delete_channel(self, channel_id: str) -> bool:
        customs = self._load_custom()
        filtered = [c for c in customs if c.id != channel_id]
        if len(filtered) != len(customs):
            self._save_custom(filtered)
            return True
        hidden_file = self.store_path.with_name("hidden_channels.json")
        hidden = set(json.loads(hidden_file.read_text(encoding="utf-8"))) if hidden_file.exists() else set()
        if any(c.id == channel_id for c in DEFAULT_CHANNELS):
            hidden.add(channel_id)
            hidden_file.write_text(json.dumps(sorted(hidden), indent=2), encoding="utf-8")
            return True
        return False

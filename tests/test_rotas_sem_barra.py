import unittest

from app.main import app


class TestRotasComESemBarra(unittest.TestCase):
    def test_rotas_colecao_suportam_com_e_sem_barra_final(self):
        caminhos = {route.path for route in app.routes}
        for recurso in ("/categorias", "/transacoes", "/metas", "/orcamentos"):
            self.assertIn(recurso, caminhos)
            self.assertIn(f"{recurso}/", caminhos)


if __name__ == "__main__":
    unittest.main()

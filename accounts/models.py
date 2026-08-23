from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create_user(self, email, password, **extra):
        if not email:
            raise ValueError("Email is required")
        email = self.normalize_email(email)
        user = self.model(email=email, **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra):
        extra.setdefault("is_staff", False)
        extra.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra)

    def create_superuser(self, email, password=None, **extra):
        extra.setdefault("is_staff", True)
        extra.setdefault("is_superuser", True)
        extra.setdefault("tenant", None)
        extra.setdefault("role", User.ROLE_OWNER)
        return self._create_user(email, password, **extra)


class Tenant(models.Model):
    PLAN_FREE = "free"
    PLAN_PAID = "paid"
    PLAN_CHOICES = [(PLAN_FREE, "Free"), (PLAN_PAID, "Paid")]

    name = models.CharField(max_length=120)
    plan = models.CharField(max_length=16, choices=PLAN_CHOICES, default=PLAN_FREE)
    credits_balance = models.PositiveIntegerField(default=0)
    api_key_hash = models.CharField(max_length=64, blank=True, default="")
    api_key_prefix = models.CharField(max_length=16, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.name


class Permission(models.Model):
    MANAGE_KNOWLEDGE_BASES = "manage_knowledge_bases"
    ADD_DOCUMENTS = "add_documents"

    code = models.SlugField(max_length=64, unique=True)
    name = models.CharField(max_length=120)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return self.code


class User(AbstractUser):
    ROLE_OWNER = "owner"
    ROLE_MEMBER = "member"
    ROLE_CHOICES = [(ROLE_OWNER, "Owner"), (ROLE_MEMBER, "Member")]

    username = None
    email = models.EmailField(unique=True)
    tenant = models.ForeignKey(Tenant, null=True, blank=True, on_delete=models.CASCADE, related_name="users")
    role = models.CharField(max_length=16, choices=ROLE_CHOICES, default=ROLE_OWNER)
    permissions = models.ManyToManyField(Permission, through="UserPermission", related_name="users", blank=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []
    objects = UserManager()

    def __str__(self):
        return self.email

    def permission_codes(self):
        if self.role == self.ROLE_OWNER:
            return list(Permission.objects.values_list("code", flat=True))
        return [perm.code for perm in self.permissions.all()]

    def has_perm_code(self, code):
        if self.role == self.ROLE_OWNER:
            return True
        return self.permissions.filter(code=code).exists()

    def has_kb_write(self):
        return self.has_perm_code(Permission.MANAGE_KNOWLEDGE_BASES)

    def has_document_write(self):
        return self.has_perm_code(Permission.ADD_DOCUMENTS)


class UserPermission(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="granted_permissions")
    permission = models.ForeignKey(Permission, on_delete=models.CASCADE, related_name="user_grants")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "permission"], name="uniq_user_permission")]
